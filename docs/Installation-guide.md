# Editing Assistant — installation guide

Editing Assistant takes footage from memory cards to your editor. It copies and verifies the files, organizes them, prepares proxies, syncs sound and creates sequences for Premiere Pro, DaVinci Resolve and Final Cut Pro. Media stays on your computer.

## What you need

- 64-bit Windows 10 or 11.
- About 500 MB for the app, plus space for the project, media copies and any proxies.
- Microsoft Edge WebView2. If it is missing, the installer offers to open Microsoft's download page.
- An NVIDIA card is optional. It can speed up conversion and transcription.
- An internet connection for the first transcription download. The app can copy, organize and export XML without this download.

## Install and choose a language

1. Double-click `AsistenteMontaje-…-instalador.exe`.
2. Choose **English** in the installer. If Windows SmartScreen shows **Windows protected your PC**, the installer is unsigned. For a copy you trust, choose **More info**, then **Run anyway**.
3. Follow the installer. It installs for your Windows user and does not require administrator rights.
4. Choose **Open Editing Assistant** at the end.
5. To change the app language, open **About**, choose **English** or **Español**, and click **Apply language**. The first launch follows Windows when it is set to Spanish or English, with English as the fallback. Projects keep the folder names they had when created.

To update, run the new installer over the current version. If it finds a separate older installation, it asks before removing it. To uninstall, use **Settings → Apps → Installed apps → Asistente de montaje → Uninstall**. Your projects and media stay on disk.

## Make your first project

1. Under **New project**, enter a name, choose where to save it and select a project type. The type sets the initial options for Prepare.
2. In **Import**, drop your cards or folders or click **Add folder…**. Click **Review before copying**, look over the summary and click **Copy and verify**.
3. Open **Prepare**, choose the steps you want and click **Start**. Press **Esc** or click **Cancel** to stop. Finished steps are reused the next time.
4. Click **Open XML folder**. Import **… — Premiere and DaVinci.xml** into Premiere Pro or DaVinci Resolve. Use **… — Final Cut and DaVinci.fcpxml** for Final Cut Pro or DaVinci Resolve. Use the prepared XML when available. If you already began editing with the quick-start XML, follow the preparation report to relink converted clips.

**Transcript** lets you search what was said and update a name glossary. The first use downloads a speech model and, on NVIDIA machines, supporting libraries. The download can be several gigabytes. **Clip review** lets you rate individual clips and leave comments. Your rating takes precedence over the script report.

For an XML without a project, choose **Just create an XML from a folder** on the first screen.

## Use a script report

1. In **Script reports and script**, choose the **Excel template** or **CSV template** and fill it in. If you use an AI tool, click **Copy AI prompt** and paste the prompt into that tool with your photos or PDF. The app itself just copies the prompt.
2. Open the completed spreadsheet with **Choose spreadsheet…**, then **Review spreadsheet**. For a table returned as text, paste it into the text box below and click **Review pasted text**. Reports with Spanish or English headings can be read in either app language.
3. Review the warnings and click **Use this report**. You can add reports from different shoot days one at a time.
4. In **Prepare**, click **Start**. The XML includes clip ratings and a **03_Assembly** sequence when there are suitable takes, with synced recorder audio where available.

## Find your files

- **XML** contains files for your editor.
- **Reports** contains import and preparation reports.
- **Documents** contains transcripts, script reports and clip review worksheets.
- **Converted** and **Proxies** contain optional files created by Prepare. A proxy uses the clip name followed by `_Proxy`.

The **Sequences** bin contains **00_Stringouts** (all media, with by-day and by-camera sequences when applicable), **01_Synced** or **01_Multicam** (or **01_Music video**), **02_Selects**, **03_Assembly** and **99_Unmatched**, depending on the project and the steps you ran. Recordings with implausible dates may be filed under **No reliable date**. Check the report for the affected files.

## If something goes wrong

- Check the app message and the report for that job.
- If an Excel template or clip review worksheet is open, close it before trying again.
- If the app closes or behaves unexpectedly, paste `%APPDATA%\AsistenteMontajeV2` into File Explorer and share `registro.log` with whoever provided the installer.

## Licenses

The app runs ffmpeg and ffprobe separately under the GPL version 3. Their licenses are available in the Start menu under **Asistente de montaje - licenses**. The `codigo-fuente-ffmpeg` folder next to the installer contains the corresponding source for ffmpeg and its libraries. If you did not receive it, ask whoever gave you the installer. It is available for at least three years.
