# LeadGen Pro

LeadGen Pro is a desktop lead-generation application designed to find and collect business leads from Google Maps.

## Features

- Search businesses on Google Maps
- Collect business information
- Extract available contact details
- Identify businesses with and without websites
- Export collected leads
- Desktop application built with Electron
- Browser automation powered by Playwright

## Project Structure

```text
leadgen-pro/
├── backend/        # Backend/application logic
├── electron/       # Electron desktop application
├── frontend/       # Frontend UI
├── package.json    # Node.js dependencies and scripts
├── package-lock.json
└── README.md

Requirements

Before running the project, make sure you have:

Node.js
npm
Python (if required by the backend)
Playwright dependencies
Installation

Clone the repository:

git clone https://github.com/YOUR-USERNAME/leadgen-pro.git
cd leadgen-pro

Install Node.js dependencies:

npm install

If the project uses a Python backend, create and activate a virtual environment and install the required Python packages according to the backend configuration.

Development

Start the application using the appropriate npm script defined in package.json.

npm run dev

The exact available commands may vary depending on the current project configuration. Check package.json if npm run dev is not available.

Building

The project contains Electron build configuration.

Generated build files such as:

dist/
build/
release/

are intentionally excluded from Git.

Run the project's configured build command from package.json to create a production build.

Important

This repository intentionally does not include:

node_modules/
dist/
build/
release/
.env files
Python virtual environments
Python cache files

These files are generated locally and should not normally be committed to Git.

Configuration

If the application requires environment variables, create a .env file locally.

Never commit API keys, passwords, tokens, database credentials, or other secrets to GitHub.

Backup Information

This repository was created from a backup/development copy of the LeadGen Pro project.

The purpose of this repository is to preserve the source code so the project can be restored or developed on another computer in the future.