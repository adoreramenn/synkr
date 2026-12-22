# synkr
# DISCLAMER: This is in essence a vibecoded slop lyric syncing application
Expect bugs and me to not know what the actual fuck I'm talking about if you do report a bug.

<sup><sub>no i dont support ai "art" its just really good at programming bullshit for me</sub></sup>

# Why the fuck did you make this?
mainly to solve a problem of mine, which was all of my favorite songs not having pre-timed lyrics easily availiable.
foobar2000, my music player, has a plugin called [OpenLyrics](https://github.com/jacquesh/foo_openlyrics) which allows you to search for lyrics and all that good stuff
anyways, the databases which openlyrics gets these from dont really have pre-timed lyrics for more niche songs.
if you had the exact same issue, enjoy this project. 

<sup><sub>claude is fucking great for making useful little programs for stuff like this.</sub></sup>

## Features

- opens MP3 and FLAC files
- lets you type, paste or load lyrics from a text file
- times each lyric line automatically
- includes a built-in player for checking and correcting timestamps
- saves standard `.lrc` files
- offers dark and light themes, and uses your system's accent color (purple if one is not provided)

## How it works

1. **"reads" the song** using FFmpeg.
2. **isolates the vocals** with [Demucs](https://github.com/facebookresearch/demucs) (optional).
3. **aligns your lyrics to the audio** with [stable-ts](https://github.com/jianfch/stable-ts) and OpenAI's Whisper `turbo` model.
4. **lets you review the result**, adjust any lines and save it.

the app doesn't write lyrics for you. You MUST supply the words.  
it works out when each line is sung. Results vary by song, so check them before saving.

## Requirements

- Windows 10 or later
- Python 3.12 (64-bit)
- Recommended: any GPU with 8GB or more of RAM. Without one, it runs on the CPU, much more slowly.

<sup><sub> Note: you can change the model to a lighter model if you have 4GB of vram by launching the setup program with the flag --light</sub></sup>
- an internet connection for setup and the first-time model downloads

## Getting started

1. run `setup.bat` once to install the dependencies (several GB).
2. run `run.bat` to start the app.
3. open a song, add the lyrics and click **Time lyrics**.
4. check the timing, then click **Save .lrc**.
