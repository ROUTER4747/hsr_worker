![HSR Worker • Your Honkai: Star Rail companion for Android](docs/cover.png)

<div align="center">

**Download HSR Worker**

[Windows x64](https://github.com/ROUTER4747/hsr_worker/releases/latest/download/HSR-Worker-windows-x64.zip)　 ✦ 　[Linux x64](https://github.com/ROUTER4747/hsr_worker/releases/latest/download/HSR-Worker-linux-x64.tar.gz)　 ✦ 　[macOS Apple Silicon](https://github.com/ROUTER4747/hsr_worker/releases/latest/download/HSR-Worker-macOS-arm64.zip)

[Setup](#install)　·　[First run](#start)　·　[Two accounts](#accounts)　·　[Farming](#farming)　·　[Modes](#modes)　·　[Troubleshooting](#help)

</div>

**HSR Worker** collects rewards, spends Trailblaze Power on your chosen targets and writes a report after each session. Honkai: Star Rail runs on your Android phone. Your computer reads the game screen over USB, sends taps and lets you take over whenever you need to.

![Farm a relic set by name, select a team and choose how much power to spend](docs/farm.png)

| I want to… | Go to |
| :--- | :--- |
| Check my balance without starting a battle | **Rewards → Clear all → Power → Check only** |
| Claim Stellar Jade from completed achievements | **Rewards → Achievements → Collect rewards** |
| Run different plans across profiles | **Accounts → Run all** |
| Spend available power on a relic set | **Farm → Relics → select a set → All power** |
| Split power across multiple targets | **Farm → Queue & limits → Add target** |
| Play a Currency Wars match | **Modes → Currency Wars → Start** |
| Review a session or share a report | **Reports → Show in folder** |

<a id="install"></a>
## ✦ Set up your computer and phone

Download the archive for your computer from [Releases](https://github.com/ROUTER4747/hsr_worker/releases/latest). Each package includes the desktop app, recognition models, Android service and ADB. Keep the extracted files together. You can verify the archive against `SHA256SUMS.txt` in the same release.

| Computer | Installation |
| :--- | :--- |
| Windows x64 | Extract the ZIP to a local folder and open **hsr_worker.exe**. If the phone is missing, check the manufacturer's Android USB driver. |
| Linux x64 | Extract with `tar -xzf HSR-Worker-linux-x64.tar.gz`, enter the extracted directory and run `./hsr_worker`. Built on Ubuntu 22.04. Requires GTK 3 and permission to access the USB device. |
| macOS 14+ · Apple Silicon | Extract the ZIP and move **HSR Worker.app** to Applications. The app is locally signed and has no Apple notarization. If you trust the release, use **System Settings → Privacy & Security → Open Anyway** after the first launch attempt. |

1. Use an **Android 10 or newer** phone with the international version of Honkai: Star Rail. Download game updates, set text to **English** and select **Europe**. Voice language is up to you.
2. Sign in on the phone and reach a safe area in the overworld. Finish any tutorial, update or verification prompt first.
3. Enable [Developer options and USB debugging](https://developer.android.com/studio/debug/dev-options). Connect one unlocked phone with a data cable. Authorize only a computer you trust.
4. Open HSR Worker. Wait for the phone model to appear in the top bar. Keep the device unlocked and connected throughout the run.

<a id="start"></a>
## ✦ First run

Open **Rewards**, choose **Clear all**, select **Power** and click **Check only**. Confirm the restart. The current game session closes and HSR opens on a virtual display visible under **Game screen**. Seeing your phone's home screen is normal.

Wait for **Reports** to show the balance. Check mode opens menus without starting battles or pressing reward buttons. The game itself may register a daily login. To collect rewards, return to **Rewards**, select the sections you want and choose **Collect rewards**.

**Pause** suspends further automated input while the game keeps running. **Esc** ends the session and closes the virtual display. **Close game on success** does this automatically after the entire rewards run.

<details>
<summary>Which rewards are supported?</summary>

- **Assignments** collects completed assignments and sends the same teams out again.
- **Mail** and **Support** collect eligible attachments and support credits.
- **Achievements** uses Claim All Rewards, confirms the results and checks that the claim button disappeared. It only claims achievements you already earned.
- **Daily Training** collects available activity points and milestone rewards. Individual daily missions remain manual.
- **Nameless Honor** collects mission EXP and eligible free levels with the paid track locked. Selectable rewards may need your input.
- **Express Supply Pass** handles the pop-up for an active pass. **Login calendar** supports *Aha Reckons You Need This*. Other calendars may require manual collection.

</details>

<a id="accounts"></a>
## ✦ Accounts

![Account cards with individual targets, teams and reward icons](docs/accounts.png)

1. Save your Europe logins in HSR on one Android phone. Open **Accounts → Scan accounts**, enter the total number saved and select **Scan**. The scan checks each in-game UID without spending power. Repeat it after adding or removing logins. Existing plans follow their UID.
2. Choose **Set up plan** on each card. Pick **Rewards only**, **All power**, **Set runs** or **Queue**, then select reward icons and save. For a queue, first prepare targets and limits under **Farm → Queue & limits**, then choose **Copy current queue**. Each copy is independent.
3. Tick the profiles to include. **Check** previews the selection without battling. **Run all** or **Run selected** authorizes spending regular power as specified in each selected plan. Selection resets on app restart.

<details>
<summary>View the plan editor</summary>

![Farming controls and the reward picker](docs/editor.png)

</details>

The current login goes first. HSR Worker compares masked login labels in memory and checks the UID after each switch. It may sign into skipped accounts to identify them. Only selected plans run. Reports list completed and skipped accounts. The last visited login stays active.

There is no fixed profile limit in the app. The game must retain the logins and display distinguishable saved entries. Scrolling through longer lists depends on the HSR login layout. An unknown or repeated UID, an ambiguous login or a pending battle can stop the run. Complete password and verification prompts in the game on the phone.

- **Rewards → All accounts** applies the same reward selection across the scanned roster. **Farm** keeps its separate single-profile binding. Modes use the current account. A login pass pop-up before UID verification requires all scanned profiles to be selected and allow Express Supply Pass.
- **Settings → Automatically accept HSR agreements** stays off until enabled. When enabled it persists across restarts and authorizes acceptance of the HSR Terms of Service and Privacy Policy for all accounts, including future updates. Disable it to review future changes manually. The app recognizes the two-document dialog and cannot verify document revisions.

<a id="farming"></a>
## ✦ Plan your Trailblaze Power

Search 96 targets by set, material, location or dungeon. Pick a prepared team. The app checks the maximum difficulty and reads the current power balance from the game before spending. The first battle links your farming profile.

| Plan | How it works |
| :--- | :--- |
| **All power** | Runs as many full attempts as the current balance allows. At 116 power and 40 per run, two runs leave 36. |
| **Set runs** | Stops at the chosen count or when the remaining balance is too low. |
| **Queue & limits → In order** | Runs targets by priority within session and daily limits, preserving your chosen minimum balance. |
| **Queue & limits → Up to 500** | Checks Daily Training between short batches. Stops at 500 points or when the plan runs out. |

> [!IMPORTANT]
> **Start farming** and **Start queue** authorize spending regular Trailblaze Power immediately. Queue limits and the minimum balance apply only to the queue. HSR Worker checks Quick Refill and does not buy power. Select **Stop after batch** to finish the current fights before stopping.

For **Ornaments**, prepare an active Divergent Universe save and a four-character **Preset Lineup** in Planar Ornament Extraction. Select that preset number, switch off Quick Refill and use a balance of zero Immersifiers. The run stops if the game offers item payment.

<a id="modes"></a>
## ✦ Weekly modes

![Currency Wars and the weekly mode controls](docs/modes.png)

**Open** goes to the lobby. **Start** runs one scenario. **Continue** resumes after a manual step in an open session.

- **Currency Wars · Overclock Gambit A0** resumes a match or starts one. It handles shopping, placement, upgrades, orbs and battles. If the bench overflows, it may sell one inexpensive reserve card per stage. **Game screen → Lineup** shows the recognized team.
- **Simulated Universe · World 9, IV** assists with The Hunt, blessings, resonance and combat. Navigate between zones and handle unfamiliar events yourself.
- **Divergent Universe · Cyclical Extrapolation V** opens the challenge with a prepared team and checks auto-battle. Exploration, special choices and save management stay manual.

If a scenario pauses on an unfamiliar screen, open **Game screen → Mouse input**, complete the step and select **Modes → Continue**.

<a id="help"></a>
## ✦ Reports, updates and troubleshooting

**If the game gets stuck, click Save log before restarting.** The file manager opens the export location. Review the file before sharing it and describe what you expected to happen. Nothing is submitted automatically.

A diagnostic ZIP includes the version, connection status, plan, recent actions and recognized screens. It can include screenshots with common UID areas masked. Player names and other personal details may still be visible. If the service is unresponsive, the app saves a smaller JSON file without images.

| Symptom | What to do |
| :--- | :--- |
| No USB | Unlock the phone, check the cable, authorize debugging and disconnect additional devices. |
| Login stops | Press Esc. Open HSR on the phone and check game updates, account access, agreements, English text and Europe. |
| Farming blocked after a disconnect | Verify the battle result and balance in the game. Open **Settings → Review pending battle**. Closing the record counts the full batch cost toward today's spending. |
| Missing item in the report | Check the in-game inventory. Text recognition can miss items. Each saved report covers one session. |
| Update check unavailable | Open **Settings → Check for updates** or visit [Releases](https://github.com/ROUTER4747/hsr_worker/releases). Private releases require repository access and a signed-in [GitHub CLI](https://cli.github.com/) for in-app checks. |

The app checks for stable releases on startup. Updates are downloaded and installed manually. Reports, plans and local spending history are kept in the HSR Worker folder under Windows Local AppData, Linux XDG data home or macOS Application Support.

---

HSR Worker is an unofficial project with no affiliation to HoYoverse. Game automation may put your account at risk. Compatibility varies with game updates and Android firmware.

[Build from source](docs/build.md)　·　[Credits and licenses](docs/credits.md)　·　[All releases](https://github.com/ROUTER4747/hsr_worker/releases)
