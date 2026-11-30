import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

class ApiConfig {
  static const String _prefKey = 'custom_api_base_url';
  static const String _prefMapsKey = 'custom_google_maps_key';

  static String get defaultBaseUrl {
    if (kReleaseMode) {
      return 'https://ai-powered-valet-transparency-and.onrender.com/api';
    }
    if (kIsWeb) return 'http://127.0.0.1:8000/api';
    if (defaultTargetPlatform == TargetPlatform.android) {
      // Android emulator maps 10.0.2.2 to host localhost
      return 'http://10.0.2.2:8000/api';
    }
    return 'https://ai-powered-valet-transparency-and.onrender.com/api';
  }

  static String baseUrl = defaultBaseUrl;
  static const String _defaultGoogleMapsKey = String.fromEnvironment('GOOGLE_MAPS_API_KEY', defaultValue: '');
  static String googleMapsApiKey = _defaultGoogleMapsKey;

  static Future<void> load() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(_prefKey);
    if (saved != null && saved.trim().isNotEmpty) {
      baseUrl = saved.trim();
    } else {
      baseUrl = defaultBaseUrl;
    }
    googleMapsApiKey = prefs.getString(_prefMapsKey) ?? _defaultGoogleMapsKey;
  }

  static Future<void> setCustomUrl(String url) async {
    final cleaned = url.trim().replaceAll(RegExp(r'/+$'), '');
    final prefs = await SharedPreferences.getInstance();
    if (cleaned.isEmpty) {
      await prefs.remove(_prefKey);
      baseUrl = defaultBaseUrl;
    } else {
      await prefs.setString(_prefKey, cleaned);
      baseUrl = cleaned;
    }
  }

  static Future<void> setGoogleMapsKey(String key) async {
    final cleaned = key.trim();
    final prefs = await SharedPreferences.getInstance();
    if (cleaned.isEmpty) {
      await prefs.remove(_prefMapsKey);
      googleMapsApiKey = '';
    } else {
      await prefs.setString(_prefMapsKey, cleaned);
      googleMapsApiKey = cleaned;
    }
  }
}
