#!/usr/bin/env python3
import argparse,subprocess,sys,os
p=argparse.ArgumentParser(description='Extract N evenly spaced frame snapshots and assemble PNG contact sheet');p.add_argument('input');p.add_argument('output');p.add_argument('-n','--count',type=int,default=9);a=p.parse_args()
try:
 os.makedirs(a.output+'.frames',exist_ok=True);d=float(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',a.input],text=True));files=[]
 for i in range(a.count):
  f=f'{a.output}.frames/{i:03}.jpg';subprocess.run(['ffmpeg','-y','-ss',str(d*(i+.5)/a.count),'-i',a.input,'-frames:v','1','-vf','scale=320:-1',f],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True);files.append(f)
 subprocess.run(['ffmpeg','-y']+sum((['-i',f] for f in files),[])+['-filter_complex',f'tile={min(3,a.count)}x{(a.count+2)//3}','-frames:v','1',a.output],check=True)
except Exception as e: print(f'snapshot failed: {e}',file=sys.stderr);sys.exit(1)
