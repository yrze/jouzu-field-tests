# Can Jouzu turn an empty repo into a playable file?

**Yes, when the provider supplies a working game.** In three fresh repos, Jouzu listed the directory, wrote one HTML file, read it back, and verified its checksum. Each run started with no tracked or untracked files. The browser checks ran against those three files, not the copy that supplied the provider's answer.

[Play the game](fixture.html) by downloading the file and opening it in a browser. Try the footbridge and queue for a drink. Then restart, take the passage, and help the porter. You can watch two different endings without changing the seed.

## What we tested

- **Real:** Jouzu 0.2.6, Node 24.22.3, Git and an isolated loopback provider. Each CLI run recorded two successful shell calls, one write and one read. All three files were identical. [CLI results](cli-results.json)
- **Scripted:** The provider sent the same tool calls and the same game source each time. It checked that each result reached it before it issued the next call. There is no claim that Jouzu chose the tools, designed the game or wrote the story independently.
- **Independent:** Playwright opened each emitted file in Chromium with the network offline. The checks read visible text, used the buttons and keyboard, and compared the screens after restarting and reloading. No private game state or code instrumentation was used. [Browser results](browser-results.json)
- **Not measured:** No uncoached people played. The tests cannot tell you whether someone would notice the choices on their own, enjoy the story or play twice. A creative-model run from a blank repo was not part of this control.

The eight seeds produced two different opening travel times, not eight different stories. Across the four possible routes, three catch the train with different final lines; the fourth misses it. Reload returns to the seeded opening. It does not resume a journey in progress. Screen checks covered 320×680, 360×640, 390×680 and 1280×680. A test at those widths does not certify the game on a physical phone or with a screen reader.

**What I'd keep:** The browser driver caught more than the CLI could: a correctly written file can still be an unplayable game. Use this as a quick regression check when changing the write tool or provider adapter. For a benchmark about game design, hide the reference solution, run the harness with a real model, and give only the resulting build to three people who haven't seen the brief.

## Repeat it

Linux needs Node, Git, Python 3, bubblewrap, an unprivileged user namespace, a local npm installation containing `node_modules/jouzu` at version 0.2.6, Python Playwright, and a Chromium executable. No credential or hosted provider is needed.

```sh
work=$(mktemp -d)
for i in 1 2 3; do
  mkdir "$work/$i"
  ./run-case "$work/$i" /path/to/local-jouzu-install > "$work/cli-$i.json" || exit 1
done
python3 browser-check.py "$work" --chromium /path/to/chromium > "$work/browser.json"
```

The [brief](SPEC.md) preceded the runs. The [provider](replay.py) and [browser checks](browser-check.py) have separate jobs: delivering bytes and checking what a player can do with them.
