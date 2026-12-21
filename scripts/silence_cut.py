#!/usr/bin/env python3
import argparse,re,subprocess,sys,json
p=argparse.ArgumentParser(description='Remove detected silence, retaining padded speech regions');p.add_argument('input');p.add_argument('output');p.add_argument('--noise',default='-35dB');p.add_argument('--duration',type=float,default=.5);p.add_argument('--padding',type=float,default=.15);a=p.parse_args()
try:
 q=subprocess.run(['ffmpeg','-i',a.input,'-af',f'silencedetect=noise={a.noise}:d={a.duration}','-f','null','-'],stderr=subprocess.PIPE,text=True).stderr
 sil=[(float(x),float(y)) for x,y in re.findall(r'silence_start: ([\d.]+).*?silence_end: ([\d.]+)',q,re.S)]
 d=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','json',a.input])); dur=float(d['format']['duration']); cuts=[]; pos=0
 for s,e in sil:
  end=max(pos,s-a.padding)
  if end>pos:cuts.append((pos,end))
  pos=min(dur,e+a.padding)
 if dur>pos:cuts.append((pos,dur))
 if not cuts: cuts=[(0,dur)]
 cmd=['ffmpeg','-y'];
 for s,e in cuts: cmd+=['-ss',str(s),'-t',str(e-s),'-i',a.input]
 n=len(cuts); fc=''.join(f'[{i}:v:0][{i}:a:0]' for i in range(n))+f'concat=n={n}:v=1:a=1[v][a]';cmd+=['-filter_complex',fc,'-map','[v]','-map','[a]','-c:v','libx264','-c:a','aac',a.output];subprocess.run(cmd,check=True)
except Exception as e: print(f'silence cut failed: {e}',file=sys.stderr);sys.exit(1)
