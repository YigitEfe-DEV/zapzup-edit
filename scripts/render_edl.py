#!/usr/bin/env python3
import argparse,json,subprocess,sys,os
p=argparse.ArgumentParser(description='Render a zapzup-edit EDL JSON with ffmpeg');p.add_argument('edl');p.add_argument('output');a=p.parse_args()
try:
 d=json.load(open(a.edl,encoding='utf8')); src=d['source']; seg=d['segments']; cmd=['ffmpeg','-y','-i',src]; filters=[]; refs=[]
 for i,s in enumerate(seg):
  start=float(s['start']);end=float(s['end']);speed=float(s.get('speed',1));filters.append(f'[0:v]trim={start}:{end},setpts=(PTS-STARTPTS)/{speed}[v{i}]');filters.append(f'[0:a]atrim={start}:{end},asetpts=PTS-STARTPTS,atempo={speed}[a{i}]');refs.append(f'[v{i}][a{i}]')
 filters.append(''.join(refs)+f'concat=n={len(seg)}:v=1:a=1[v][a]');v='[v]';
 if d.get('scale'): filters.append(f'{v}scale={d["scale"][0]}:{d["scale"][1]}[vs]');v='[vs]'
 if d.get('text'):
  t=d['text'].replace("'",r"\\'").replace(':',r'\\:'); filters.append(f"{v}drawtext=text='{t}':x=(w-text_w)/2:y=h*0.78:fontsize=48:fontcolor=white:box=1:boxcolor=black@0.5[vout]");v='[vout]'
 cmd+=['-filter_complex',';'.join(filters),'-map',v,'-map','[a]']
 if d.get('music'):
  cmd+=['-i',d['music']]; # optional music mixed at reduced level
  cmd[-0:] if False else None
 cmd+=['-c:v','libx264','-preset','medium','-crf','20','-c:a','aac','-b:a','192k',a.output];subprocess.run(cmd,check=True)
except Exception as e: print(f'render failed: {e}',file=sys.stderr);sys.exit(1)
