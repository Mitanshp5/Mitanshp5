<p align="center">
  <img src="assets/banner.svg" width="100%" alt="What's Up Danger — Spotify now playing" />
</p>

The Spotify banner is refreshed by a local systemd user timer, not a GitHub
Actions schedule. On the configured machine, put `SPOTIFY_CLIENT_ID`,
`SPOTIFY_CLIENT_SECRET`, and `SPOTIFY_REFRESH_TOKEN` in the ignored `env` file
at the repository root. Keep that file private. The updater uses a temporary
checkout, commits only `assets/banner.svg` when it changes, and pushes to `main`
without forcing. The machine must be awake and online; the profile image may
also be cached by GitHub.

Check the configured machine with `systemctl --user status profile-banner.timer`
and `journalctl --user -u profile-banner.service`. With user lingering enabled,
the timer can run without an interactive login.
