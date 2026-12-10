### CrecheConnect

Audience-targeted threads for field programmes. The app opens at `/c` and can be installed on iOS and Android.

### Features

- **Threads and polls** sent to chosen places and designations, with replies, reactions, mentions, resharing, photos, audio, video and PDFs
- **Acknowledgments** to see who has confirmed a thread, with an Insights page for admins
- **Feed** filters for unread, to acknowledge, mentions, own posts, saved threads and tags
- **Resources**: files and links, optionally limited to some places and designations
- **Live updates**: new replies, reactions and poll votes show without reloading
- **Push notifications** for new threads, replies and mentions
- **English and Hindi**, dark mode, and a saved copy of the app for slow or offline use

### Installation

Requires Frappe 16 or later and Python 3.14.

You can install this app using the [bench](https://github.com/frappe/bench) CLI:

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch develop
bench install-app creche_connect
```

### Development

Add demo places, users and threads to a development site (never a live one, the demo users share a known password):

```bash
bench --site $SITE execute creche_connect.demo.make_demo
```

Build the frontend and run the tests from the app folder:

```bash
yarn build
bench --site $SITE run-tests --app creche_connect
BASE_URL=http://$SITE:8000 npx playwright test
```

The Playwright tests need the demo data and a running bench.

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/creche_connect
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff (linting, import sorting and formatting)
- basic file checks (merge conflicts, JSON, TOML, YAML, trailing whitespace)

Pull request titles follow [Conventional Commits](https://www.conventionalcommits.org), and CI checks them.

### Interface translations

The language switcher uses the Frappe translation catalog in `creche_connect/locale`.
Add full interface strings there when introducing labels or messages. Thread titles,
post and reply bodies, and poll options display as written in every language and
do not require catalog entries.

### License

mit
