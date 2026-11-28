# AI Valet Platform — Flutter Mobile App

Flutter client for the **AI-Powered Valet Transparency and Vehicle Security Platform**, connected to the FastAPI backend (`backend/`).

## Prerequisites
1. Install the [Flutter SDK](https://docs.flutter.dev/get-started/install) and add `flutter\bin` to your system `PATH`.
2. Start the FastAPI backend on port `8000` (see root `README.md` or run `run_backend.bat`).

## Setup & Run
```bash
cd flutter_app

# Generate Android / iOS / Windows / Web platform runner folders
flutter create .

# Fetch dependencies
flutter pub get

# Run on Android Emulator, Chrome, or Windows Desktop
flutter run
```

## Backend URL Configuration
- **Android Emulator**: Defaults to `http://10.0.2.2:8000/api`
- **Windows / Web / iOS Simulator**: Defaults to `http://127.0.0.1:8000/api`
- **Physical Phone**: Tap the **gear/network icon** on the Login screen and enter your PC's LAN IP (e.g., `http://192.168.1.10:8000/api`). Also start Uvicorn with `--host 0.0.0.0`.
