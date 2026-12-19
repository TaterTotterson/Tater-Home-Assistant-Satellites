<p align="center">
  <a href="https://taterassistant.com">
    <img src="images/tater-home-assistant-satellites-logo.png" alt="Tater Home Assistant Satellites" width="420"/>
  </a>
</p>

# Tater Home Assistant Satellites

Connect your Tater satellites directly to **Home Assistant**. Use Assist to
control lights and set timers, or play music and announcements across rooms.
The bridge works without the Tater Assistant add-on.

[Get started](#get-started) · [Supported devices](#supported-devices) ·
[Wake words](#wake-words) · [User guide](docs/user-guide.md)

## Get started

You'll need administrator access to **Home Assistant 2026.6 or newer**,
a working Assist pipeline, and a [satellite running Tater firmware](#supported-devices).

### 1. Install the bridge

- **Home Assistant 2026.11 or newer** — [Open in Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=TaterTotterson&repository=Tater-Home-Assistant-Satellites&category=integration).
- **Home Assistant 2026.6–2026.10** — [Open in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=TaterTotterson&repository=Tater-Home-Assistant-Satellites&category=integration).

Install **Tater Native Satellites** and restart Home Assistant. Then go to
**Settings → Devices & services → Add integration**, search for **Tater Satellite**,
and add it.

If the link doesn't open, follow the [installation guide](docs/user-guide.md#installation).

### 2. Pair your satellite

1. Open **Tater Satellites** in the Home Assistant sidebar and select
   **Add satellite**. Note the server address and pairing code. The code
   expires after 10 minutes.
2. Join the satellite's setup Wi-Fi network from a phone or computer.
   On most devices the name starts with `Tater-Setup-`.
   If the setup page doesn't open, visit <http://192.168.4.1>.
3. Enter your home Wi-Fi details, the Home Assistant address, and the pairing
   code. Save and wait for the satellite to appear online.

Try **“Hey Tater, what time is it?”** The satellite uses your preferred Assist
pipeline. You can choose another under the satellite's **Voice** settings.

## Supported devices

| Device | Firmware guide |
| --- | --- |
| Home Assistant Voice Preview Edition (Voice PE), Satellite1, ReSpeaker XVF3800, ESP32-S3-BOX-3 | [Tater Native](https://github.com/TaterTotterson/Tater-Native-Firmware) |
| Original M5Stack Atom Echo (experimental) | [Atom Echo guide](https://github.com/TaterTotterson/Tater-Native-Firmware/blob/main/main/boards/atom_echo/README.md) |
| Supported Amazon Echo, Dot, Show, and Spot models | [Tater Echo](https://github.com/TaterTotterson/Tater-Echo-Firmware#supported-devices) |
| ThirdReality Voice & Music Assistant S420 | [Tater ThirdReality](https://github.com/TaterTotterson/Tater-ThirdReality-Voice-Firmware) |
| Satellite1 HAT with a Raspberry Pi Zero 2 W | [Tater SAT1 RPi](https://github.com/TaterTotterson/Tater-SAT1-RPi) · Choose **Satellite only** |

## Wake words

Start with **Hey Tater**, the built-in wake word. To change it, open
**Voice defaults → Wake profile** and choose a **Model source**.

- **Wake Word Catalog** — pick a ready-made phrase. You can also
  [browse or request a wake word](https://taterwakewords.com/).
- **Custom JSON URL** — paste a model link from the Trainer or GitHub.
  A `.wake-bundle.json` file can include a boundary model to preserve the start
  of your command and a verifier to reduce false wakes. Older ESPHome JSON
  files also work.
- **Upload a microWakeWord model** — choose a local `.tflite` file for wake
  detection only.

Select **Save and update all satellites** to apply the [shared wake profile](docs/user-guide.md#configure-wake-words).

## Explore the bridge

Features vary by device and firmware.

| I want to… | Guide |
| --- | --- |
| Reduce false wakes from TV or background speech | [Wake Verifier](docs/user-guide.md#wake-verifier) |
| Choose which satellite answers when several hear me | [Wake arbitration](docs/user-guide.md#wake-arbitration) |
| Play music in several rooms or pair two speakers | [Tater Audio](docs/user-guide.md#tater-audio-stereo-and-multi-room-playback) |
| Broadcast a message or call another room | [Intercom](docs/user-guide.md#push-to-talk-intercom) or [Sat Chat](docs/user-guide.md#sat-chat) |
| Connect a nearby Bluetooth device | [Bluetooth](docs/user-guide.md#bluetooth-through-a-satellite) |
| Get camera alerts or greet visitors | [Awareness](docs/user-guide.md#awareness-camera-alerts) or [Doorbell](docs/user-guide.md#doorbell-greetings-and-live-camera-popups) |
| Use my own language and speech models | [Assistant → Mini-Tater](docs/user-guide.md#tater-assistant-mode) |
| Design a Home Assistant dashboard | [Dashboard Studio](docs/dashboard-studio.md) |

## Updates and help

- **Bridge** — install updates from **Settings → Updates** or HACS, then restart Home Assistant.
- **Satellite firmware** — open [Firmware & recovery](docs/user-guide.md#firmware-updates-and-recovery) in **Tater Satellites**.

[Pairing help](docs/user-guide.md#pair-a-satellite) · [USB Ethernet and PoE](docs/user-guide.md#usb-ethernet-and-poe) ·
[Release notes](https://github.com/TaterTotterson/Tater-Home-Assistant-Satellites/releases/latest) ·
[Changelog](CHANGELOG.md) ·
[Report a problem](https://github.com/TaterTotterson/Tater-Home-Assistant-Satellites/issues)

[GNU AGPL v3](LICENSE) · [Tater Trademark Policy](TRADEMARKS.md)
