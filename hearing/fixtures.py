"""Deterministic synthetic diagnostic recordings. Never plays audio or opens devices."""
import argparse
import json
from pathlib import Path
import wave
import numpy as np


def signals(rate=48000, seconds=4):
    t=np.arange(round(rate*seconds))/rate
    rng=np.random.default_rng(703)
    noise=rng.normal(0,.05,len(t))
    spectral=np.fft.rfft(noise)
    freq=np.fft.rfftfreq(len(t),1/rate)
    spectral[(freq<3000)|(freq>6000)]=0
    harsh=np.fft.irfft(spectral,n=len(t));harsh*=.08/max(float(np.sqrt(np.mean(harsh**2))),1e-12)
    return {
        'clean': .12*np.sin(2*np.pi*343*t)+.08*np.sin(2*np.pi*731*t)+.06*np.sin(2*np.pi*1307*t),
        'silence': np.zeros(len(t)),
        'clipped': np.clip(1.5*np.sin(2*np.pi*997*t),-1,1),
        'hum50': .1*np.sin(2*np.pi*50*t)+.04*np.sin(2*np.pi*100*t)+.03*np.sin(2*np.pi*150*t),
        'hum60': .1*np.sin(2*np.pi*60*t)+.04*np.sin(2*np.pi*120*t)+.03*np.sin(2*np.pi*180*t),
        'noise': noise,
        'feedback_like': .005*10**(24*t/max(seconds,1e-6)/20)*np.sin(2*np.pi*1000*t),
        'low_band': .15*np.sin(2*np.pi*80*t),
        'harsh_band': harsh,
    }


def write_fixtures(directory):
    root=Path(directory);root.mkdir(parents=True,exist_ok=True)
    audio=signals()
    if any((root/(name+'.wav')).exists() for name in audio):
        raise FileExistsError('Fixture recordings already exist; choose a new directory')
    for name,data in audio.items():
        with (root/(name+'.wav')).open('xb') as handle:
            with wave.open(handle,'wb') as wav:
                wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(48000)
                wav.writeframes((np.clip(data,-1,1)*32767).astype('<i2').tobytes())
    return [str(root/(name+'.wav')) for name in audio]


def main():
    parser=argparse.ArgumentParser(description='Create synthetic WAV fixtures only; no playback')
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    print(json.dumps({'synthetic_only':True,'files':write_fixtures(args.output)},indent=2))


if __name__=='__main__':main()
