#!/bin/zsh
# The pretend microphone for ear_e2e.cjs: three sentences with pauses in a slightly noisy room.
cd "${0:A:h}/../../local/sim_test"; n=1; for t in 我想要一把手枪 这个机器人是干嘛的 每次我握拳，就来一个星星; do say -v 'Flo (Chinese (China mainland))' -o ear_$n.aiff $t; n=$((n+1)); done; q=(-f lavfi -i anullsrc=r=48000:cl=mono)
ffmpeg -v error -y -t 7 $q -i ear_1.aiff -t 13 $q -i ear_2.aiff -t 14 $q -i ear_3.aiff -t 60 $q -filter_complex "[1]aresample=48000[a];[3]aresample=48000[b];[5]aresample=48000[c];[0][a][2][b][4][c][6]concat=n=7:v=0:a=1[o];anoisesrc=r=48000:a=0.004:d=110[n];[o][n]amix=inputs=2:duration=first:normalize=0[m]" -map "[m]" -ar 48000 -ac 1 -c:a pcm_s16le ear.wav && ls -la ear.wav
