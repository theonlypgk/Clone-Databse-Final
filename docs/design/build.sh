#!/bin/sh
# Builds the design document. Needs pdflatex and rsvg-convert.
cd "$(dirname "$0")" || exit 1
python3 ../erd/draw_erd.py
for f in erd_keys erd_full; do rsvg-convert -f pdf -o ../erd/$f.pdf ../erd/$f.svg; done
rsvg-convert -z 2 -o ../erd/erd.png ../erd/erd_full.svg
for i in 1 2 3; do pdflatex -interaction=nonstopmode -jobname=SATrack_Design_Document satrack_design.tex > /dev/null; done
grep -E "^!|Overfull|undefined|multiply|Output" SATrack_Design_Document.log
rm -f *.aux *.log *.out *.toc
