# AI Valet Platform — Mobile App & Cloud Backend Guide

This architecture pairs the **FastAPI Backend** (ready for cloud hosting on **Render**) with the **Flutter Mobile App**, integrating **Google Maps** and **dedicated phone-based GPS vehicle tracking**.

---

## 1. API Keys & Services Required

| Service / Key | What it is used for | Where & How to Get It | Cost |
| :--- | :--- | :--- | :--- |
| **Google Maps API Key** | Displays the live satellite/road map, renders the vehicle marker, and draws the geofence boundary circle in the Flutter app. | **Google Cloud Console**:<br>1. Go to [https://console.cloud.google.com/](https://console.cloud.google.com/)<br>2. Create a new project (e.g. `AI-Valet-Project`).<br>3. Navigate to **APIs & Services -> Library**.<br>4. Enable **Maps SDK for Android** (for Android phones) and **Maps JavaScript API** (for Web).<br>5. Go to **Credentials -> Create Credentials -> API key**.<br>6. Copy your API key. | Free tier ($200 monthly free credit from Google Cloud, which is thousands of map loads). |
| **Render Account** | Hosts the Python FastAPI backend in the cloud so both mobile phones can communicate over cellular/Wi-Fi anywhere without needing local network sharing. | **Render**:<br>1. Sign up at [https://render.com/](https://render.com/) with GitHub or email.<br>2. No credit card required for the free tier web service. | Free tier included. |
| **Location Services (GPS)** | Reads device hardware GPS coordinates (Latitude, Longitude, Speed, Course) on the vehicle phone. | **Built into the smartphone** (Hardware GPS / Android Location Services). Handled automatically via `geolocator`. | Free (Device hardware). |

---

## 2. Deploying Backend to Render (Step-by-Step)

The project includes an optimized [`render.yaml`](file:///c:/Users/Smriti%20Saxena/AI%20VALET/render.yaml) blueprint configured specifically for the backend web service.

### Option A: Using Render Blueprints (Automatic)
1. Push your repository to GitHub (or create a private repository containing `backend/` and `render.yaml`).
2. Log in to [dashboard.render.com](https://dashboard.render.com).
3. Click **New +** -> **Blueprint**.
4. Connect your GitHub repository.
5. Render detects `render.yaml` and deploys the FastAPI backend automatically.

### Option B: Manual Web Service Setup
1. On Render, click **New +** -> **Web Service**.
2. Connect your GitHub repository.
3. Configure settings:
   - **Name**: `ai-valet-backend`
   - **Root Directory**: `backend`
   - **Environment**: `Python`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Add Environment Variables:
   - `APP_ENV`: `production`
   - `DB_DIALECT`: `sqlite`
5. Click **Create Web Service**.
6. When deployment finishes, Render provides your public URL:
   `https://ai-valet-backend.onrender.com`

Your API endpoint will be:
`https://ai-valet-backend.onrender.com/api`

---

## 3. Configuring the Flutter App

### A. Set the Backend URL in the App
You can change the backend URL directly in the app without rebuilding:
1. Open the Flutter app.
2. Tap the **Network/Settings gear icon** in the top right corner of the Login screen.
3. Enter your Render backend URL:
   `https://ai-valet-backend.onrender.com/api`
4. Tap **Save**. The app remembers this URL across restarts.

*(For local testing on your PC, you can use `http://10.0.2.2:8000/api` for emulator or `http://<YOUR-PC-IP>:8000/api` for Wi-Fi.)*

### B. Add your Google Maps API Key
1. **Android**:
   Open `flutter_app/android/app/src/main/AndroidManifest.xml` and replace:
   ```xml
   <meta-data
       android:name="com.google.android.geo.API_KEY"
       android:value="YOUR_ACTUAL_GOOGLE_MAPS_KEY_HERE" />
   ```
2. **Web (Optional)**:
   In `flutter_app/web/index.html`:
   ```html
   <script src="https://maps.googleapis.com/maps/api/js?key=YOUR_ACTUAL_GOOGLE_MAPS_KEY_HERE"></script>
   ```

---

## 4. Two-Phone Workflow: Phone as Vehicle GPS Tracker

As designed in the project specification, a dedicated Android smartphone is kept in the vehicle to act as the real-time IoT GPS beacon:

### Phone 1 (Inside the Vehicle — GPS Tracker Mode)
1. Open the AI Valet Flutter app on the secondary phone.
2. On the Login screen, tap the cyan button:
   **📱 Use this phone as Vehicle GPS Tracker**
3. Select or type the active ticket ID (e.g. `1` or `TKT-VALET-202602`).
4. Set the update frequency (e.g. *Every 5 sec*).
5. Tap **START VEHICLE GPS TRANSMISSION**.
6. Grant location permission ("While using the app" / "Always allow").
7. The phone continuously reads its GPS antenna and transmits live latitude, longitude, and speed directly to the Render cloud backend. Place this phone securely in the car glove compartment or center console.

### Phone 2 (Customer / Staff / Admin — Tracking & Monitoring)
1. Open the app on the primary phone and log in (or tap **Customer** / **Staff** / **Admin** for instant evaluation).
2. Go to the active ticket and tap **Live Google Map**:
   - Displays the vehicle's live position on Google Maps.
   - Shows real-time speed, vehicle status, and last ping time.
   - Visualizes the hotel geofence perimeter (500m radius circle).
   - If the vehicle leaves the perimeter or exceeds 35 km/h, the app alerts:
     **⚠️ PERIMETER BREACHED!**
3. Staff and Admin can also test scenarios using the **Test Joyride Alert** and **Test Normal Path** buttons.
