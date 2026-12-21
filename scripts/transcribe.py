#!/usr/bin/env python3
import argparse,json,subprocess,sys
p=argparse.ArgumentParser(description='Transcribe speech to word JSON and SRT (optional Whisper dependency)');p.add_argument('input');p.add_argument('--output',default='transcript');p.add_argument('--model',default='base');p.add_argument('--language',default=None);a=p.parse_args()
try:
 try:
  from faster_whisper import WhisperModel
  model=WhisperModel(a.model,device='auto',compute_type='int8'); segs,_=model.transcribe(a.input,word_timestamps=True,language=a.language)
  rows=[{'start':w.start,'end':w.end,'text':w.word.strip()} for s in segs for w in (s.words or [])]
 except ImportError:
  try:
   import whisper
   m=whisper.load_model(a.model); result=m.transcribe(a.input,language=a.language,word_timestamps=True)
   rows=[{'start':w['start'],'end':w['end'],'text':w['word'].strip()} for s in result['segments'] for w in s.get('words',[])]
  except ImportError: raise RuntimeError('Install optional faster-whisper or openai-whisper to transcribe.')
 with open(a.output+'.words.json','w',encoding='utf8') as f: json.dump(rows,f,ensure_ascii=False,indent=2)
 def ts(x):
  ms=int(x*1000);return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
 with open(a.output+'.srt','w',encoding='utf8') as f:
  for i,w in enumerate(rows,1): f.write(f"{i}\n{ts(w['start'])} --> {ts(w['end'])}\n{w['text']}\n\n")
 print(f'Wrote {a.output}.words.json and .srt ({len(rows)} words)')
except Exception as e: print(f'transcription failed: {e}',file=sys.stderr);sys.exit(1)
