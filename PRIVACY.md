# Privacy

XiphLoad saves settings and download history under the user's home directory in `.idm_downloader`. Entries can include complete URLs, local paths, filenames, transfer status and server metadata. URLs can contain temporary access credentials. Keep this folder private. Partial downloads may remain in the selected destination.

The app contacts download servers and redirect destinations for link checks and transfers. Media extraction through [yt-dlp](https://github.com/yt-dlp/yt-dlp) may contact the source site, related APIs and media hosts. These providers receive network requests and apply their own privacy policies. FFmpeg may process media locally. Windows Defender may use cloud protection or sample submission according to [Windows privacy settings](https://privacy.microsoft.com/privacystatement).

Optional clipboard prefill reads a link only when you open Add URL without a supplied link. Copying a link alone does not trigger a network request or start a download. The extension runs on supported pages to locate video elements. It can read download URLs and filenames, and send them to the local desktop app. Automatic interception defaults to enabled and can be turned off in the popup. Remove the extension to stop its page integration entirely.

The local bridge is not an authenticated channel. Other local programs may submit requests. Review unfamiliar links before starting a transfer. The application has no project-operated analytics or account service.

Never post download history, URLs containing tokens, browser profiles, signing material or unredacted screenshots in public issues.
