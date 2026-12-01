import 'dart:async';
import 'dart:convert';
import 'package:http/http.dart' as http;
import '../core/api_config.dart';

class ApiException implements Exception {
  final String message;
  final int? statusCode;

  ApiException(this.message, [this.statusCode]);

  @override
  String toString() => message;
}

class ApiService {
  static String? _token;
  // Render Free Tier cold-start takes ~45-60s after inactivity.
  static const Duration _requestTimeout = Duration(seconds: 75);

  static void setToken(String? token) {
    _token = token;
  }

  /// Non-blocking health check to wake up Render Free Tier container early.
  static Future<bool> warmUpBackend() async {
    try {
      final uri = Uri.parse('${ApiConfig.baseUrl}/health');
      final res = await http
          .get(uri, headers: _headers(jsonBody: false))
          .timeout(_requestTimeout);
      return res.statusCode >= 200 && res.statusCode < 300;
    } catch (_) {
      return false;
    }
  }

  static Map<String, String> _headers({bool jsonBody = true}) {
    final headers = <String, String>{};
    if (jsonBody) {
      headers['Content-Type'] = 'application/json';
    }
    if (_token != null && _token!.isNotEmpty) {
      headers['Authorization'] = 'Bearer $_token';
    }
    return headers;
  }

  static dynamic _handleResponse(http.Response response) {
    final bodyText = response.body.trim();
    dynamic decoded;
    if (bodyText.isNotEmpty) {
      try {
        decoded = jsonDecode(bodyText);
      } catch (_) {
        decoded = bodyText;
      }
    }

    if (response.statusCode >= 200 && response.statusCode < 300) {
      return decoded;
    }

    String errMsg = 'Request failed (${response.statusCode})';
    if (decoded is Map && decoded['detail'] != null) {
      errMsg = decoded['detail'].toString();
    } else if (decoded is String && decoded.isNotEmpty) {
      errMsg = decoded;
    }
    throw ApiException(errMsg, response.statusCode);
  }

  static Future<dynamic> _execute(Future<http.Response> Function() fn) async {
    try {
      final res = await fn().timeout(_requestTimeout);
      return _handleResponse(res);
    } on TimeoutException {
      throw ApiException(
        'Cloud server took too long to wake up (${ApiConfig.baseUrl}). '
        'Please wait a few seconds and try again.',
      );
    } on http.ClientException catch (e) {
      throw ApiException('Network error: ${e.message}');
    }
  }

  static Future<dynamic> get(String path) async {
    final uri = Uri.parse('${ApiConfig.baseUrl}$path');
    return _execute(() => http.get(uri, headers: _headers(jsonBody: false)));
  }

  static Future<dynamic> post(String path, {Map<String, dynamic>? body}) async {
    final uri = Uri.parse('${ApiConfig.baseUrl}$path');
    return _execute(
      () => http.post(
        uri,
        headers: _headers(),
        body: body != null ? jsonEncode(body) : null,
      ),
    );
  }

  static Future<dynamic> put(String path, {Map<String, dynamic>? body}) async {
    final uri = Uri.parse('${ApiConfig.baseUrl}$path');
    return _execute(
      () => http.put(
        uri,
        headers: _headers(),
        body: body != null ? jsonEncode(body) : null,
      ),
    );
  }

  // ---- Auth ----
  static Future<Map<String, dynamic>> login(String email, String password) async {
    final data = await post('/auth/login', body: {'email': email, 'password': password});
    return Map<String, dynamic>.from(data);
  }

  static Future<Map<String, dynamic>> register({
    required String fullName,
    required String email,
    required String phone,
    required String password,
    String role = 'customer',
  }) async {
    final data = await post('/auth/register', body: {
      'full_name': fullName,
      'email': email,
      'phone': phone,
      'password': password,
      'role': role,
    });
    return Map<String, dynamic>.from(data);
  }

  // ---- Vehicles ----
  static Future<List<dynamic>> getVehicles() async {
    return List<dynamic>.from(await get('/vehicles'));
  }

  static Future<Map<String, dynamic>> createVehicle(Map<String, dynamic> body) async {
    return Map<String, dynamic>.from(await post('/vehicles', body: body));
  }

  // ---- Tickets ----
  static Future<List<dynamic>> getTickets({String? status}) async {
    final q = status != null ? '?status_filter=$status' : '';
    return List<dynamic>.from(await get('/tickets$q'));
  }

  static Future<Map<String, dynamic>> createTicket(Map<String, dynamic> body) async {
    return Map<String, dynamic>.from(await post('/tickets', body: body));
  }

  static Future<Map<String, dynamic>> getTicketQr(String uuidOrId) async {
    return Map<String, dynamic>.from(await get('/tickets/$uuidOrId/qr'));
  }

  static Future<Map<String, dynamic>> assignSlot(int ticketId, int slotId) async {
    return Map<String, dynamic>.from(
      await put('/tickets/$ticketId/assign-slot', body: {'slot_id': slotId}),
    );
  }

  static Future<Map<String, dynamic>> updateTicketStatus(int ticketId, String status) async {
    return Map<String, dynamic>.from(
      await put('/tickets/$ticketId/status', body: {'status': status}),
    );
  }

  static Future<Map<String, dynamic>> payTicket(int ticketId, {String method = 'upi'}) async {
    return Map<String, dynamic>.from(
      await post('/tickets/$ticketId/pay?payment_method=${Uri.encodeComponent(method)}'),
    );
  }

  // ---- Parking ----
  static Future<List<dynamic>> getParkingSlots() async {
    return List<dynamic>.from(await get('/parking/slots'));
  }

  static Future<Map<String, dynamic>> getParkingStats() async {
    return Map<String, dynamic>.from(await get('/parking/stats'));
  }

  static Future<Map<String, dynamic>> toggleSlotStatus(int slotId) async {
    return Map<String, dynamic>.from(await put('/parking/slots/$slotId/toggle-status'));
  }

  // ---- Retrieval ----
  static Future<Map<String, dynamic>> requestRetrieval(int ticketId) async {
    return Map<String, dynamic>.from(
      await post('/retrieval/request', body: {'ticket_id': ticketId}),
    );
  }

  static Future<List<dynamic>> getRetrievalQueue() async {
    return List<dynamic>.from(await get('/retrieval/queue'));
  }

  static Future<Map<String, dynamic>> updateRetrievalStatus(int requestId, String status) async {
    return Map<String, dynamic>.from(
      await put('/retrieval/$requestId/status?new_status=$status'),
    );
  }

  // ---- Tracking & Security ----
  static Future<Map<String, dynamic>> getGeofence() async {
    return Map<String, dynamic>.from(await get('/tracking/geofence'));
  }

  static Future<Map<String, dynamic>> simulateTracking(int ticketId, String scenario) async {
    return Map<String, dynamic>.from(
      await post('/tracking/simulate/$ticketId?scenario=$scenario'),
    );
  }

  static Future<Map<String, dynamic>> getLatestPhoneLocation(int ticketId) async {
    return Map<String, dynamic>.from(await get('/tracking/ticket/$ticketId/latest'));
  }

  static Future<List<dynamic>> getTrackingHistory(int ticketId, {int limit = 100}) async {
    return List<dynamic>.from(await get('/tracking/ticket/$ticketId?limit=$limit'));
  }

  static Future<Map<String, dynamic>> logGpsLocation({
    required int ticketId,
    required double latitude,
    required double longitude,
    double speedKmh = 0.0,
    double heading = 0.0,
    bool isSimulated = false,
  }) async {
    return Map<String, dynamic>.from(
      await post('/tracking/log', body: {
        'ticket_id': ticketId,
        'latitude': latitude,
        'longitude': longitude,
        'speed_kmh': speedKmh,
        'heading': heading,
        'is_simulated': isSimulated,
      }),
    );
  }

  static Future<List<dynamic>> getGpsDevices() async {
    return List<dynamic>.from(await get('/tracking/devices'));
  }

  static Future<Map<String, dynamic>> assignGpsDevice(
    String deviceId,
    int ticketId, {
    bool release = false,
  }) async {
    return Map<String, dynamic>.from(
      await post('/tracking/devices/assign', body: {
        'device_id': deviceId,
        'ticket_id': ticketId,
        'release': release,
      }),
    );
  }

  // ---- Inspection Approval ----
  static Future<Map<String, dynamic>> getInspectionDecision(int ticketId) async {
    return Map<String, dynamic>.from(await get('/inspection/$ticketId/decision'));
  }

  static Future<Map<String, dynamic>> submitInspectionDecision(
    int ticketId,
    String decision, {
    String notes = '',
  }) async {
    return Map<String, dynamic>.from(
      await post('/inspection/$ticketId/decision', body: {
        'decision': decision,
        'notes': notes,
      }),
    );
  }

  static Future<List<dynamic>> getSecurityAlerts() async {
    return List<dynamic>.from(await get('/security/alerts'));
  }

  static Future<Map<String, dynamic>> resolveAlert(int alertId, String notes) async {
    return Map<String, dynamic>.from(
      await put('/security/alerts/$alertId/resolve', body: {'resolution_notes': notes}),
    );
  }

  // ---- Predictions & Admin ----
  static Future<Map<String, dynamic>> estimateRetrieval(Map<String, dynamic> features) async {
    return Map<String, dynamic>.from(await post('/predictions/estimate', body: features));
  }

  static Future<Map<String, dynamic>> getAdminKpis() async {
    return Map<String, dynamic>.from(await get('/admin/kpis'));
  }

  static Future<List<dynamic>> getNotifications() async {
    return List<dynamic>.from(await get('/notifications'));
  }
}
