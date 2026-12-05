---
title: "What the SDK does not do"
description: "No network calls of its own, no installs while running, no sandbox promises."
---

> Read this page on the While25 docs site: [www.while25.com/docs/reference/what-the-sdk-does-not-do](https://www.while25.com/docs/reference/what-the-sdk-does-not-do)

- **No network calls of its own.** The SDK makes none (only the package
  installer reaches the internet), and everything `while25.*` gives you comes
  through While25. Nothing stops your own code making them: Requests,
  yfinance or ccxt work as they do anywhere else. What you fetch that way is
  yours to trust, and an order your code sends to a venue directly (with ccxt,
  or a broker's own API) skips every check While25 makes and never shows
  in the platform.
- **No installs while it runs.** Anything pip can install is yours to add
  before you deploy: from the Marketplace, or listed in `requirements.txt`
  (see "Your own files and packages"). While a strategy or trading App runs,
  its packages can't change.
- **No sandbox promises.** Your script is your responsibility. While25 enforces
  its own risk limits on the money path and nothing more.
