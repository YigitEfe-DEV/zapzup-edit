#!/usr/bin/env python3
import argparse,json,sys
p=argparse.ArgumentParser(description='Convert word timestamp JSON to styled ASS captions');p.add_argument('words');p.add_argument('output');p.add_argument('--preset',choices=['tiktok-bold','karaoke-highlight','minimal'],default='tiktok-bold');p.add_argument('--max-words',type=int,default=4);p.add_argument('--width',type=int,default=1080);p.add_argument('--height',type=int,default=1920);a=p.parse_args()
try:
 words=json.load(open(a.words,encoding='utf8')); size=66 if a.preset!='minimal' else 48; color='&H00FFFFFF'; outline='&H00000000'
 with open(a.output,'w',encoding='utf8') as f:
  f.write(f'[Script Info]\nScriptType: v4.00+\nPlayResX: {a.width}\nPlayResY: {a.height}\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\nStyle: Main,Arial,{size},{color},&H0000FFFF,{outline},&H80000000,-1,0,1,4,1,2,60,60,240,1\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n')
  def ts(x):
   cs=int(x*100);return f'{cs//360000:01}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}'
  for i in range(0,len(words),a.max_words):
   batch=words[i:i+a.max_words]; text=' '.join(('\\\\c&H0000FFFF&'+w['text']+'\\\\c&HFFFFFF&') if a.preset=='karaoke-highlight' else w['text'] for w in batch).replace('{','\\{').replace('}','\\}')
   f.write(f"Dialogue: 0,{ts(batch[0]['start'])},{ts(batch[-1]['end'])},Main,,0,0,0,,{text}\n")
except Exception as e: print(f'caption generation failed: {e}',file=sys.stderr);sys.exit(1)
