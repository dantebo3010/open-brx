#!/bin/sh
# Double-click this file in Finder to set up and start Mission Control on a Mac. It opens a Terminal window and
# runs ./start.sh from this folder, the same as typing it. Keep the window open while Mission Control runs.
cd "$(dirname "$0")" || exit 1
exec sh ./start.sh "$@"
