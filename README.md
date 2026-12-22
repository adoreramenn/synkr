# synkr
# DISCLAIMER: This is in essence a vibecoded slop lyric syncing application
Expect bugs and me to not know what the actual fuck I'm talking about if you do report a bug.

***/btw no i dont support ai "art" its just really good at programming bullshit for me***

# Why the fuck did you make this?
mainly to solve a problem of mine, which was all of my favorite songs not having pre-timed lyrics easily available.
foobar2000, my music player, has a plugin called [OpenLyrics](https://github.com/jacquesh/foo_openlyrics) which allows you to search for lyrics and all that good stuff
anyways, the databases which openlyrics gets these from dont really have pre-timed lyrics for more niche songs.
if you had the exact same issue, enjoy this project. 

## Features
- opens MP3 and FLAC files
- lets you type, paste or load lyrics from a text file
- times each lyric line automatically
- includes a built-in player for checking and correcting timestamps
- saves standard `.lrc` files
- offers dark and light themes. uses your accent color on windows, and purple on linux, because i cant figure out for the life of me how to hook into the bajillion DE's on linux
- drag and drop songs (or a .txt of lyrics) straight onto the window
## How it works

1. **"reads" the song** using FFmpeg.
2. **isolates the vocals** with [Demucs](https://github.com/facebookresearch/demucs) (optional).
3. **aligns your lyrics to the audio** with [stable-ts](https://github.com/jianfch/stable-ts) and OpenAI's Whisper `turbo` model.
4. **lets you review the result**, adjust any lines and save it.

the app doesn't write lyrics for you. you MUST supply the words.  
it works out when each line is sung. results vary by song, so check them before saving.

## Requirements

- Windows 10 or later
- Python 3.12 (64-bit)
- Recommended: any GPU with 8GB or more of RAM. without one, it runs on the CPU, much more slowly.

<sup><sub> *Note: you can change the model to a lighter model if you have 6GB (or less) of vram by launching the setup program with the flag --light*</sub></sup>
- an internet connection for setup and the first-time model downloads


## GPU support
* NVIDIA: what i actually use - most stable,
* Intel Arc: experimental, i don't own one
* AMD: experimental, also don't own one. on windows you need windows 11 (unfortunately) and Python 3.13
* no supported GPU: runs on your CPU. go make a sandwich or tea idk

#Getting started (Windows)
1. run `setup.bat` once to install the dependencies (several GB).
2. run `run.bat` to start the app.
3. open a song, add the lyrics and click **Time lyrics**.
4. check the timing, then click **Save .lrc**.

## Getting started (Linux CLI)
run `bash setup.sh` once, then `bash run.sh` whenever you want to use it.

on Ubuntu/Debian you need the packages `python3-venv` and `libxcb-cursor0`, so install those with a package manager of your choice

heads up: i haven't actually tested the linux side yet, so good luck!
### for the "i use arch btw" guy
(dont worry, ive got an arch install, this has been tested.)

`sudo pacman -S uv xcb-util-cursor`, then `uv python install 3.12`, then
`PATH="$(dirname "$(uv python find 3.12)"):$PATH" bash setup.sh`
## Known issues
* screaming, heavy effects, overlapping vocals and long held notes can throw the timing off a little
* include every repeated chorus in your lyrics, or things get weird
* lines like `[Chorus]` get skipped on purpose
