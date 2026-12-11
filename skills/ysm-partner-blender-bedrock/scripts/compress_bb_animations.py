#!/usr/bin/env python3
"""Bounded-error BB animation compression and optional native Bedrock story export."""
import argparse
import collections
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

CORE = ('idle combat_idle walk run dash jump_air land combat_equip combat_stow '
        'combo_1 combo_2 combo_3 combo_4 combo_full skill ultimate hurt_light hurt_heavy downed '
        'revive nodding social_signature face_blink gaze_dart face_focus face_happy '
        'face_angry face_worry face_talk').split()
def encoded(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
def vec(key):
    points = key.get('data_points', [])
    if len(points) != 1 or set(points[0]) != set('xyz'):
        return None
    try:
        values = tuple(float(points[0][axis]) for axis in 'xyz')
        return values if all(map(math.isfinite, values)) else None
    except (ValueError, TypeError):
        return None
def error(values, times, approx, i, lo, hi):
    f = (times[i]-times[lo])/(times[hi]-times[lo])
    return math.dist(values[i], tuple(x+(y-x)*f for x,y in zip(approx[lo],approx[hi])))
def simplify(keys, channel, limit, report, keep_defaults):
    values = list(map(vec, keys))
    times = [k.get('time',0) for k in keys]
    if (None in values or any(a>=b for a,b in zip(times,times[1:])) or
        any(k.get('interpolation','linear')!='linear' for k in keys)):
        report['protected_tracks'] += 1
        return keys
    default = (1.,)*3 if channel=='scale' else (0.,)*3
    if all(v==values[0] for v in values):
        if values[0]==default and not keep_defaults:
            report['default_tracks_removed'] += 1
            return []
        keys, values, times = keys[:1], values[:1], times[:1]
        report['constant_tracks_kept_as_one'] += 1
    # Scaling affects child geometry, so keep exact scale samples.
    if channel=='scale':
        return keys
    rounded = [tuple(round(x,3) for x in v) for v in values]
    approx = [q if math.dist(q,v)<=limit else v for q,v in zip(rounded,values)]
    keep = {0,len(keys)-1}
    stack = [(0,len(keys)-1)]
    while stack:
        lo,hi=stack.pop()
        if hi<=lo+1:
            continue
        worst,i=max((error(values,times,approx,i,lo,hi),i) for i in range(lo+1,hi))
        if worst>limit:
            keep.add(i)
            stack.extend(((lo,i),(i,hi)))
    indices=sorted(keep)
    for i in indices:
        # Keep original precision when three decimal places would exceed the bound.
        keys[i]['data_points']=[dict(zip('xyz',approx[i]))]
    peak=max(math.dist(values[i],vec(keys[i])) for i in indices)
    for lo,hi in zip(indices,indices[1:]):
        peak=max(peak,max((error(values,times,approx,i,lo,hi) for i in range(lo+1,hi)),default=0))
    assert peak<=limit+1e-12
    report['max_error'][channel]=max(report['max_error'][channel],peak)
    return [keys[i] for i in indices]
def compress(clips, args, report):
    for clip in clips:
        for animator in clip['animators'].values():
            old=animator.get('keyframes',[])
            tracks=collections.defaultdict(list)
            keep=set()
            for k in old:
                ch=k['channel']
                if ch in ('position','rotation','scale'):
                    tracks[ch].append(k)
                else:
                    keep.add(id(k))
            for ch,keys in tracks.items():
                keys.sort(key=lambda k:k.get('time',0))
                limit=args.rotation if ch=='rotation' else args.position
                keep.update(map(id,simplify(keys,ch,limit,report,args.keep_defaults)))
            if 'keyframes' in animator:
                animator['keyframes']=[k for k in old if id(k) in keep]
def keycount(clips):
    return sum(len(tr.get('keyframes',[])) for a in clips for tr in a['animators'].values())
def split(m,args,out,label,report):
    cfg=json.loads(args.contract.read_bytes()) if args.contract else {}
    aliases=cfg.get('aliases',{}); clips=m['animations']
    if set(aliases)-set(CORE):
        raise ValueError('Unknown canonical keys in aliases')
    extras=cfg.get('supplements',[])
    bones={g['uuid'] for g in m.get('groups',[])}
    for a in extras:
        if any(t.get('type','bone')=='bone' and uid not in bones for uid,t in a['animators'].items()):
            raise ValueError('Supplement references absent skeleton bone')
    by_key={c['name'].split('.')[-1]:c for c in clips+extras}
    if len(by_key)!=len(clips)+len(extras):
        raise ValueError('Ambiguous animation keys across namespaces/supplements')
    sources=[aliases.get(k,k) for k in CORE]
    missing=[k for k,v in zip(CORE,sources) if v not in by_key]
    if missing or len(set(sources))!=len(CORE):
        raise ValueError(f'{len(CORE)} distinct authored clips required; missing {missing}')
    # Only the split derivative receives the explicitly configured bone-name adapter.
    renames=cfg.get('bone_names',{})
    effective={}
    for group in m.get('groups',[]):
        name=renames.get(group['name'], group['name'])
        effective[group['uuid']]=name
    if len(set(effective.values()))!=len(effective):
        raise ValueError('Ambiguous rig name after remapping')
    if set(renames)-{g['name'] for g in m.get('groups',[])}:
        raise ValueError('Unknown source bone in adapter')
    for group in m.get('groups',[]):
        group['name']=effective[group['uuid']]
    for a in clips+extras:
        for uid,tr in a['animators'].items():
            if uid in effective:
                tr['name']=effective[uid]
    face={'iris_left','iris_right','eyelid_left','eyelid_right','brow_left','brow_right','mouth'}
    for slot in CORE[-7:]:
        a=by_key[aliases.get(slot,slot)]
        driven={effective.get(uid) for uid,tr in a['animators'].items() if tr.get('keyframes')}
        if not driven or not driven<=face:
            raise ValueError(f'{slot} must exclusively drive the seven face controls: {driven}')
    if not face<=set(effective.values()) or not 12<=by_key[aliases.get('idle','idle')]['length']<=18:
        raise ValueError('Runtime requires seven face bones and a 12–18 second idle')
    report['bone_names']=renames
    selected=set(sources)
    story=[]; omitted={}
    for a in clips:
        k=a['name'].split('.')[-1]
        if k in selected:
            continue
        if k in cfg.get('omit',{}):
            omitted[k]=cfg['omit'][k]
        elif re.match(r'^(normal_stop_|normal_to_|combo_chain_|combo_\d+_(?:stop|to_))',k) or k.endswith('_combat'):
            omitted[k]='legacy bridge or duplicate state'
        else:
            story.append(a)
    # Export using native Blockbench conventions (including event timelines).
    staging=out/'story-source.bbmodel'
    staging.write_bytes(encoded(dict(m,animations=story)))
    target=out/(label+'_story_pack.animation.json')
    subprocess.run([str(args.story_exporter.resolve()),str(staging),str(target)],check=True)
    exported=json.loads(target.read_bytes())
    if set(exported['animations'])!={a['name'] for a in story}:
        raise ValueError('Bedrock exporter lost or renamed animations')
    target.write_bytes(encoded(exported))
    staging.unlink()
    runtime=[]
    for k,v in zip(CORE,sources):
        a=by_key[v].copy()
        a['name']=a['name'][:-len(v)]+k
        runtime.append(a)
    (out/(label+f'_runtime_{len(CORE)}.bbmodel')).write_bytes(encoded(dict(m,animations=runtime)))
    report.update(core_sources=dict(zip(CORE,sources)),story=[a['name'] for a in story],
                  omitted=omitted,supplement_names=[a['name'] for a in extras],runtime_keys=keycount(runtime))
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('--out',required=True,type=Path,help='New output directory')
    p.add_argument('--rotation',type=float,default=.15)
    p.add_argument('--position',type=float,default=.02)
    p.add_argument('--keep-defaults',action='store_true',help='Keep one default key for overriding layered poses')
    p.add_argument('--split-story',action='store_true')
    p.add_argument('--contract',type=Path,help='JSON with aliases, authored supplements and explicit omission reasons')
    p.add_argument('--story-exporter',type=Path,default=Path(__file__).with_name('export_bedrock_story.cjs'),help='Native exporter executable: INPUT.bbmodel OUTPUT.animation.json')
    args=p.parse_args()
    if args.split_story and not args.story_exporter:
        p.error('--split-story requires --story-exporter')
    if not all(math.isfinite(x) and x>=0 for x in (args.rotation,args.position)):
        p.error('Tolerances must be finite and nonnegative')
    final=args.out.resolve()
    if final.exists():
        p.error('Output directory already exists')
    final.parent.mkdir(parents=True,exist_ok=True)
    raw=args.source.read_bytes();m=json.loads(raw);a=m['animations'];label=args.source.stem
    report=dict(source_sha256=hashlib.sha256(raw).hexdigest(),source_bytes=len(raw),
                before_keys=keycount(a),source_clips=len(a),default_tracks_removed=0,
                constant_tracks_kept_as_one=0,protected_tracks=0,max_error={'rotation':0,'position':0})
    out=Path(tempfile.mkdtemp(dir=final.parent,prefix='.bb-stage-'))
    try:
        compress(a,args,report)
        full=encoded(m);(out/(label+'_compressed.bbmodel')).write_bytes(full)
        report.update(after_keys=keycount(a),compressed_bytes=len(full))
        if args.split_story:
            split(m,args,out,label,report)
        report['files_bytes']={f.name:f.stat().st_size for f in out.iterdir()}
        (out/'report.json').write_bytes(encoded(report))
        if final.exists():
            raise FileExistsError(final)
        os.rename(out,final)
    finally:
        if out.exists():shutil.rmtree(out)
if __name__=='__main__':
    main()
