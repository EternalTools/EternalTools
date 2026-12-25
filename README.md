<p align="center">
  <img src="icone.png" alt="EternalTools" width="128">
</p>

# EternalTools

> One app to install, update and open all the EternalTools: dubs, cuts, Blu-ray, YouTube and more, always **without
> losing quality**. Every tool is a **channel**, like on the Nintendo Wii. Everything is free.

🇧🇷 **[Leia em português](README.pt-BR.md)** (full documentation)

<p align="center">
  <a href="https://github.com/EternalTools/EternalTools/releases/latest/download/EternalTools-Instalador.exe"><b>⬇ Download EternalTools for Windows</b></a>
</p>

<p align="center">
  <img src="docs/en/demo.gif" alt="Installing and opening a tool in EternalTools" width="760">
</p>

## Install

1. Download **EternalTools-Instalador.exe** from the link above and open it.
2. If **"Windows protected your PC"** appears, click **More info**, then **Run anyway**. Windows shows this for new
   programs without a paid signature.
3. On the EternalTools screen, click **⬇ Install** on the tool you want.

No Python, no administrator password and no FFmpeg to download: when a tool needs it, EternalTools installs it too.
Works on Windows 10 and 11 (64-bit). The interface is in English and Portuguese (**Options**, the round button).

## The tools

| Channel | What it does |
|---|---|
| **EternalDub** | adds dubs (or a disc's audio) to a high-quality video, without re-encoding |
| **EternalCut** | saves clips from MKV movies losslessly (also as MP4) |
| **EternalFanEdit** | builds the definitive version of a movie with scenes from other sources |
| **EternalRemux** | Blu-ray (ISO, folder or disc) to MKV, losslessly |
| **EternalTube** | downloads YouTube videos in the highest quality, with the page saved alongside |
| **EternalQuality** | compares copies of the same video and points out the best-looking one |
| **OldWebSounding** | FLAC music to the classic MP3 of the Flash games era (formerly EternalFlash) |
| **EternalAtalhos** | key combinations that open your programs |
| **Acervo** | a tracker for digitizations, VHS tapes, remuxes and recovered videos |

A new tool shows up on the screen by itself when it is released.

## Updates

- When a new version comes out, the channel shows **↑** and an **Update** button. The down arrow at the bottom updates
  everything at once, EternalTools included.
- The old version is only removed after the new one has been downloaded, verified and installed.
- To uninstall a tool: right-click its channel ▸ **Uninstall**. Only what EternalTools installed is deleted.

**Internet:** EternalTools only talks to GitHub, to check for new versions and download them. No account, no ads, no
data collection.

## For developers

- Run from source with `Iniciar_EternalTools.bat`; build the .exe with `Gerar_EXE.bat`.
- The installer is built by GitHub for every version: `.github/workflows/build-windows.yml` and `EternalTools.iss`.
- With **Publish** checked in Options, the cloud button sends new tools and updates to GitHub.

## License

MIT. See [LICENSE](LICENSE).
