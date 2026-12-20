# PythonASCIIKoiPondTerminal

**Web version:** https://koipond-three.sudarshantechlabs.com

![License: MIT](https://img.shields.io/badge/license-MIT-green) ![Python 3](https://img.shields.io/badge/python-3-blue) ![Terminal](https://img.shields.io/badge/platform-terminal-black)

> A pond drawn in coloured ASCII letters in your terminal. Koi swim under the lily pads and come to the food you drop, or switch to butterflies, dragonflies or fireflies.

PythonASCIIKoiPondTerminal is a single Python script with no dependencies. Twelve koi in five classic patterns cruise a dark pond with moving light on the water. Click the pond and five pellets land with a ripple, and every koi in range turns and swims to them. Press `2`, `3` or `4` for butterflies, dragonflies or a night pond full of fireflies, and click to make them scatter. It draws in 24-bit colour with plain text characters.

## Screenshots

![PythonASCIIKoiPondTerminal screenshot 1](screenshots/screenshot-1.jpg)
![PythonASCIIKoiPondTerminal screenshot 2](screenshots/screenshot-2.jpg)
![PythonASCIIKoiPondTerminal screenshot 3](screenshots/screenshot-3.jpg)
![PythonASCIIKoiPondTerminal screenshot 4](screenshots/screenshot-4.jpg)
![PythonASCIIKoiPondTerminal screenshot 5](screenshots/screenshot-5.jpg)

## Overview

Every animal is a set of points in a pond 80 units tall. Each frame the simulation moves them, the points are dropped into the terminal grid, and each character cell shows a letter picked by its brightness, in its colour. A koi is a chain of dots: the head leads with a slow sine wobble and the body follows, which gives the swimming bend. The simulation is a line-for-line port of the one in the three.js twin, [ThreeJSASCIIKoiPond](https://github.com/SUDARSHANCHAUDHARI/ThreeJSASCIIKoiPond), so the same seed gives the same pond in both. Everything uses the Python standard library.

## Features

- **Koi** in five patterns: kohaku (white and red), sanke (white, red and black), showa (black, red and white), ogon (gold) and chagoi (bronze scales), with a waving tail and paddling fins. Koi swim under the lily pads.
- **Feeding**: click the pond or press `F`. Koi within range turn toward the nearest pellet, speed up and eat it with a ripple. Uneaten pellets fade after 15 seconds.
- **Butterflies** in four colours (morpho blue, monarch orange, cabbage white, sulphur yellow) with flapping wings.
- **Dragonflies** in blue, green and red that hover, then dart to a new spot.
- **Fireflies** on a night pond, each pulsing on and off at its own pace with a soft glow.
- A click scatters the butterflies, dragonflies and fireflies near it.
- Lily pads with notches and two flowers, and moving light on the water.
- Each animal has its own backdrop: open water for the koi, a grass meadow with small flowers for the butterflies, and a pond edged with reeds and cattails for the dragonflies and fireflies (dark at night).
- A status line with the animal count, pellets on the water, how many were eaten and how many koi are swimming to food.
- The pond scales to fit the terminal.
- A one-frame snapshot mode (`--at`) that prints plain text and exits.

## Usage

```sh
git clone https://github.com/SUDARSHANCHAUDHARI/PythonASCIIKoiPondTerminal.git
cd PythonASCIIKoiPondTerminal
```

From this folder:

```sh
python3 koi_pond.py
python3 koi_pond.py --animal firefly --count 120
python3 koi_pond.py --at 10          # print one plain-text frame at 10 seconds and exit
```

Tip: shrink the terminal font (`Cmd -`) for bigger, more detailed animals. The live view needs a terminal of at least 40 × 16 characters.

## Keys

- Mouse click: feed the koi, or scatter the other animals
- `1`-`4` animal (koi, butterfly, dragonfly, firefly)
- `F` feed (or startle) at a random spot
- `+` / `-` more or fewer animals
- `Space` pause
- `R` restart
- `Q` or `Esc` quit

## Options

- `--animal {koi,butterfly,dragonfly,firefly}`: start animal (default `koi`)
- `--count N`: how many animals (default 12 koi, 16 butterflies, 10 dragonflies or 70 fireflies; at most 30, 40, 30 or 160)
- `--at T`: print one plain-text frame at T seconds and exit

## Requirements

- Python 3, standard library only. Nothing to install.
- A terminal with truecolor (24-bit) support, such as iTerm2, Kitty, WezTerm or Windows Terminal.
- Keyboard and mouse controls need a POSIX terminal (macOS or Linux). Elsewhere the pond plays without them.

## How It Works

- **Simulation.** `make_sim`, `step_sim` and `poke` are a line-for-line port of the three.js page's simulation, with the same mulberry32 generator and value noise. Koi are chains of 16 dots: the head turns toward where it wants to go and every other dot keeps a fixed distance from the one in front. A pellet within 28 units pulls a koi at 1.7× its cruising speed; a click drops 5 pellets and pushes flying animals within 30 units away.
- **Static layers.** For each terminal size and animal, `Canvas` works out once the two noise fields behind the water light, the backdrop (meadow, or reeds along the banks) and which cells the lily pads cover. Pads are left out of the meadow and off the reed banks. Terminal cells are about twice as tall as they are wide, and the pond is measured with that in mind, so the animals keep their shape.
- **Each frame.** `render()` scrolls the water light, adds the ripples, lays the backdrop over them, draws the koi, then the lily pads on top of them, then the pellets and flying animals, then the soft firefly glow. Each cell's letter comes from its brightest colour channel over ` .,:-~=+*vxo%#&W@`. Each koi's body colours are worked out once, because its pattern never changes.

## Tech Stack

- **Language**: Python 3, standard library only — no `pip install`, no `requirements.txt`
- **Rendering**: 24-bit ANSI escape codes, one letter per terminal cell from the ` .,:-~=+*vxo%#&W@` ramp
- **Input**: `termios` and `tty` for cbreak-mode keys and SGR mouse clicks, both optional — without them (Windows) the pond plays without controls
- **Maths**: mulberry32, hash and value noise ported from the three.js twin
- **Build**: none

## License

MIT © 2026 Sudarshan Kishor Chaudhari (SudarshanTechLabs) — see [LICENSE](LICENSE).

---

## About

I'm Sudarshan Kishor Chaudhari, a Senior Quality Engineer, Test Automation specialist, and AI systems builder based in Bangkok, Thailand.

I have 13+ years of experience in software quality engineering, working across SaaS, fintech, gaming, web, mobile, cloud, and digital signage platforms. My background combines hands-on test automation with QA leadership, test strategy, CI/CD, release quality, production investigation, and cross-platform validation.

Alongside my professional QA career, I run [SudarshanTechLabs](https://sudarshantechlabs.com/), my independent engineering and product lab where I design, build, test, and ship software across Android, web, AI, cybersecurity, developer tooling, and cross-platform applications.

### What I work on

- ⚙️ **Quality Engineering & Test Automation** — Playwright, Selenium, Cypress, Appium, API testing, automation frameworks, end-to-end testing, CI/CD, release gates, GitHub Actions, risk-based testing, and production validation
- 🤖 **AI Systems & Automation** — AI agents, multi-agent orchestration, MCP servers, AI-assisted QA, prompt tooling, developer workflows, automation systems, and Claude Code plugins
- 📱 **Mobile & Cross-Platform Applications** — Android applications built with Kotlin and Jetpack Compose, Google Play releases, automated build and publishing pipelines, and cross-platform development spanning iOS, web, Windows, and macOS
- 🌐 **Web Applications & Platforms** — Full-stack applications using Next.js, TypeScript, Firebase, Cloudflare, REST APIs, and modern web infrastructure
- 🛠️ **Developer Tooling & CLI Engineering** — Rust, Python, TypeScript, CLI utilities, multi-repository tooling, build automation, release tooling, and engineering productivity systems
- 🛡️ **Cybersecurity & Observability** — Threat detection, log analysis, security auditing, vulnerability assessment, monitoring, and security-focused developer tools
- 📺 **Digital Signage & Device Platforms** — Content validation, playback testing, device compatibility, production investigation, monitoring, and QA across diverse hardware and operating-system environments

My work sits at the intersection of quality engineering, automation, AI, and software development. I approach products with a QA mindset from the beginning: understanding failure modes, designing for testability, automating repetitive work, and building release confidence into the engineering process.

Through SudarshanTechLabs, I also build products and tools from idea to production, covering architecture, development, testing, CI/CD, release automation, monitoring, and ongoing maintenance.

🌐 [sudarshantechlabs.com](https://sudarshantechlabs.com/) · 💼 [LinkedIn](https://linkedin.com/in/sudarshan-chaudhari) · 🐙 [GitHub](https://github.com/SUDARSHANCHAUDHARI) · ✉️ [sunny.sudarshan@gmail.com](mailto:sunny.sudarshan@gmail.com)
