#!/usr/bin/env python3
import argparse,subprocess,sys
p=argparse.ArgumentParser(description='Reframe to aspect ratio with crop or blurred padding');p.add_argument('input');p.add_argument('output');p.add_argument('--ratio',choices=['9:16','1:1','16:9'],default='9:16');p.add_argument('--mode',choices=['crop','blur-pad'],default='blur-pad');a=p.parse_args(); w,h=map(int,a.ratio.split(':'))
if a.mode=='crop': vf=f'crop=w=min(iw,ih*{w}/{h}):h=min(ih,iw*{h}/{w}),scale=trunc(1080*{w}/{h}/2)*2:trunc(1080/2)*2'
else: vf=f'scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=black'
if a.ratio!='9:16' and a.mode=='blur-pad':
 W,H={'1:1':(1080,1080),'16:9':(1920,1080)}[a.ratio]; vf=f'scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2'
try: subprocess.run(['ffmpeg','-y','-i',a.input,'-vf',vf,'-c:v','libx264','-c:a','aac',a.output],check=True)
except Exception as e: print(e,file=sys.stderr);sys.exit(1)
