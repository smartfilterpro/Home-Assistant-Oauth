# SmartFilterPro – Home Assistant Integration

SmartFilterPro connects your smart thermostat to 
<a href="https://smartfilterpro.com" target="_blank" rel="noopener noreferrer">SmartFilterPro</a>, allowing you to:

- Monitor HVAC runtime directly in Home Assistant  
- Track filter usage hours automatically  
- Get reminders when it’s time to replace your filter  
- Sync with your SmartFilterPro account for automatic filter ordering

---

## Installation

### Option A: Marketplace (recommended, Home Assistant 2026.11 or newer)

SmartFilterPro isn't in the Marketplace's public list yet, so you add it once from its GitHub link.

1. Connect Home Assistant to GitHub if you haven't already: **Settings → Devices & services → Marketplace → ⋮ → Reconfigure**, then follow the steps (a free GitHub account is enough). Without this the Marketplace can't add SmartFilterPro and may say "Repository not found".
2. Go to **Settings → Marketplace** and select **Add from link** (the link icon next to the search bar).
3. Under **GitHub link**, enter `smartfilterpro/Home-Assistant-Oauth` and select **Add**. If it asks for a **Type**, choose **Integration**.
4. Open **SmartFilterPro**, select **Install**, then **Install** again.
5. Restart Home Assistant if it asks you to (a notice under **Settings → System → Repairs** can do it for you).

<!-- ha-marketplace:exclude-start -->
Shortcut once GitHub is connected (if it shows "Repository not found", use the steps above):

<a href="https://my.home-assistant.io/redirect/marketplace_repository/?owner=smartfilterpro&repository=Home-Assistant-Oauth&category=integration" target="_blank" rel="noopener noreferrer">
  <img src="https://my.home-assistant.io/badges/marketplace_repository.svg" alt="Open in your Home Assistant Marketplace">
</a>
<!-- ha-marketplace:exclude-end -->

**Still on Home Assistant 2026.10 or older?** Use HACS: **⋮ → Custom repositories**, add `https://github.com/smartfilterpro/Home-Assistant-Oauth` as type **Integration**, download SmartFilterPro and restart. When you update Home Assistant, the Marketplace takes over what HACS installed.

### Option B: Manual install

1. Download `smartfilterpro.zip` from the latest release on <a href="https://github.com/smartfilterpro/Home-Assistant-Oauth/releases/latest" target="_blank" rel="noopener noreferrer">GitHub</a>.  
2. Unzip it into `/config/custom_components/smartfilterpro/` (the folder must contain `manifest.json`).  
3. Restart Home Assistant.

Manual installs don't get update notices; repeat these steps to update.

---

## Configuration

After installation and restart, add the integration:

<a href="https://my.home-assistant.io/redirect/config_flow_start?domain=smartfilterpro" target="_blank" rel="noopener noreferrer">
  <img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Add Integration to My Home Assistant">
</a>

1. If setup didn't open by itself after installing, click the button above or go to **Settings → Devices & services → Add integration**.  
2. Search for **SmartFilterPro**.  
3. If asked where to sign in, choose **SmartFilterPro** (the development option is for testers).  
4. A SmartFilterPro page opens. Sign in the way you do in the SmartFilterPro app (**Apple, Google or email**), then choose **Allow**. A page saying **Signed in to SmartFilterPro** appears; go back to Home Assistant (on iPhone, tap **◀ Home Assistant** at the top left) and setup carries on.  
5. Choose the thermostat to link, then the Home Assistant climate entity to track. If you leave that on **Skip (no thermostat)**, you'll see filter status but Home Assistant sends no runtime. Thermostats marked **status only** are connected to SmartFilterPro another way (for example Ecobee or Nest): Home Assistant shows their filter status and reset button but sends no runtime for them, so nothing is counted twice.  

Home Assistant never sees your password. The integration gets its own sign-in from SmartFilterPro.

**"Repository smartfilterpro/Home-Assistant-Oauth not found" in the Marketplace:** the Marketplace only knows SmartFilterPro after you add it from its link. Connect GitHub, then use **Add from link** as in Option A.

**"Not loaded" or "Integration 'smartfilterpro' not found" after updating Home Assistant:** your setup is still there but the integration's files are missing. Install it again from the Marketplace (above) and restart; you don't need to add the integration again.

**Where the sign-in comes back to:** SmartFilterPro sends you back to your Home Assistant at the address you're using it on, so the phone or computer you set it up from must be able to open that address (it already does if you're using Home Assistant on it). If that address isn't known, it falls back to **My Home Assistant** (`https://my.home-assistant.io/redirect/oauth`), which needs `my:` (part of `default_config:`) in `configuration.yaml`.

**"400: Bad Request" or setup stuck after Allow in the iPhone app (0.3.1 and earlier):** update to 0.3.2 or later and add SmartFilterPro again. Earlier versions came back through My Home Assistant, which iOS opens in the Home Assistant app in place of the setup dialog.

**Upgrading from 0.2.x:** entries you already set up with email and password keep working; nothing to do. The email and password form is gone, so new entries use Sign in with SmartFilterPro.

---

## Choosing a version

The Marketplace only offers **published GitHub Releases** of this repository, never raw branches.

- **Stable releases** (`v0.1.0`, `v0.2.0`, …) are what every user sees and gets under **Settings → Updates**.
- **Beta releases** (`v0.2.0-beta.1`, …) are marked *pre-release*. The Marketplace hides them unless you enable and turn on the **Pre-release** switch on the SmartFilterPro device under **Settings → Devices & services → Marketplace**. Use these only when SmartFilterPro support asks you to test a fix.
- To install a different version, open SmartFilterPro in the Marketplace and choose **⋮ → Install another version**. To undo an update, restoring a backup is safer.

The version shown in Home Assistant (Settings → Devices & Services → SmartFilterPro) always matches the release tag.

## Environment (for testers)

When you add the integration, Home Assistant asks where to sign in: **SmartFilterPro** (production) or **SmartFilterPro (dev / test)**. Choose production unless SmartFilterPro support asked you to test against the development environment. The choice sets both the SmartFilterPro app you sign in to and the server the integration reports runtime to, so the two always match.

---

## Requirements

- Home Assistant `2024.6.0` or newer  
- A SmartFilterPro account with your thermostat already added in the SmartFilterPro app (setup stops if the account has none)  
- A `climate` entity that reports `hvac_action` (heating, cooling, fan, idle). You can check it under **Developer tools → States**  

---

## Support

- Issues: <a href="https://github.com/smartfilterpro/Home-Assistant-Oauth/issues" target="_blank" rel="noopener noreferrer">GitHub Issues</a>  
- How it works and what is sent: <a href="https://smartfilterpro.com/connected_account_home_assistant" target="_blank" rel="noopener noreferrer">SmartFilterPro for Home Assistant</a>  
- Email: support@smartfilterpro.com  

---

## License

The integration code in this repository is released under the [MIT License](LICENSE). It covers this code only, not the SmartFilterPro name, app or service.

---

## Disclaimer

This is a community integration and is **not yet part of Home Assistant Core**. The Marketplace shows a reminder that community integrations aren't reviewed by the Home Assistant project.

---

## For maintainers: branches and releases

- `dev` is where changes land first. `main` only receives merges from `dev` once they have been tested.
- Merging to `main` publishes nothing. Users get a version only when a **GitHub Release** is published, so a release is a deliberate step.
- To release: bump `"version"` in `custom_components/smartfilterpro/manifest.json` on `dev`, merge to `main`, then on GitHub choose **Releases → Draft a new release**, create tag `v<that version>` on `main`, and publish. Tick **pre-release** only for a `-beta.N` version.
- The *Release* workflow then checks that the tag and the manifest version agree, that pre-release is ticked for betas and not otherwise, and attaches `smartfilterpro.zip` for manual installs. If the check fails, fix the manifest and re-tag; Marketplace users never see a mismatched version.
- The *Validate* workflow runs Home Assistant's `hassfest` and the HACS action (the checks the Marketplace catalog requires) on every push and pull request.

## For maintainers: the public Marketplace catalog

Until SmartFilterPro is in the public catalog (the `hacs/default` list, which the Marketplace reads), users add it from the link above. To be listed, the *HACS validation* job must pass with no ignored checks, which also needs these repository settings: a description, topics, issues turned on, and a license. A full GitHub release must exist, and the catalog pull request to `hacs/default` must come from a personal GitHub account, not the organization. Reviews can take months.
