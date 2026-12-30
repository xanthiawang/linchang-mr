#!/bin/zsh
# Makes the pretend webcam picture and microphone sound for hands_e2e.cjs: the gesture pictures one after another, and a synthetic voice.
cd "${0:A:h}/../.."; I=local/hand_images_2026-12-28; O=local/sim_test
part() { print "file '$PWD/$I/$1.png'\nduration $2" }
{ part point 3; part pinch 5; part point 6; part fist 2; part point 2; part victory 2; part point 2; part thumbs_up 2; part point 30; print "file '$PWD/$I/point.png'" } > $O/list.txt
ffmpeg -v error -y -f concat -safe 0 -i $O/list.txt -vf "scale=640:360:force_original_aspect_ratio=increase,crop=640:360,fps=30,format=yuvj420p" -c:v mjpeg -q:v 4 $O/hands.mjpeg
say -v Tingting -r 170 -o $O/voice.aiff "${1:-我一握拳，就来一个星星}" && ffmpeg -v error -y -i $O/voice.aiff -af "adelay=3900,apad=whole_dur=60" -ar 48000 -ac 1 -c:a pcm_s16le $O/voice.wav
ls -la $O
