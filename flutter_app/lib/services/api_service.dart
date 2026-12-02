import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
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
  static VoidCallback? onUnauthorized;
  // Render Free Tier cold-start takes ~45-60s after inactivity.
  static const Duration _requestTimeout = Duration(seconds: 75);

  static bool get hasToken => _token != null && _token!.isNotEmpty;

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
    if (response.statusCode == 401 && hasToken && !errMsg.toLowerCase().contains('invalid email')) {
      onUnauthorized?.call();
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

  static Future<dynamic> delete(String path) async {
    final uri = Uri.parse('${ApiConfig.baseUrl}$path');
    return _execute(() => http.delete(uri, headers: _headers(jsonBody: false)));
  }

  // ---- Auth (Valet Staff & Management only) ----
  static Future<Map<String, dynamic>> login(String email, String password) async {
    final data = await post('/auth/login', body: {'email': email, 'password': password});
    return Map<String, dynamic>.from(data);
  }

  // ---- Staff Vehicle Registration & Tickets ----
  static Future<Map<String, dynamic>> registerVehicle({
    required String customerName,
    required String customerPhone,
    required String licensePlate,
    required String brand,
    required String model,
    required String color,
    required int slotId,
    String vehicleType = 'Sedan',
    String? notes,
  }) async {
    final data = await post('/tickets/register-vehicle', body: {
      'customer_name': customerName,
      'customer_phone': customerPhone,
      'license_plate': licensePlate,
      'brand': brand,
      'model': model,
      'color': color,
      'vehicle_type': vehicleType,
      'slot_id': slotId,
      'notes': notes,
    });
    return Map<String, dynamic>.from(data);
  }

  static Future<Map<String, dynamic>> uploadInspectionPhoto({
    required int ticketId,
    required String filePath,
    required String angle,
    String phase = 'check_in',
  }) async {
    final uri = Uri.parse('${ApiConfig.baseUrl}/inspection/upload/$ticketId');
    final req = http.MultipartRequest('POST', uri);
    if (_token != null && _token!.isNotEmpty) {
      req.headers['Authorization'] = 'Bearer $_token';
    }
    req.fields['phase'] = phase;
    req.fields['angle'] = angle;
    req.files.add(await http.MultipartFile.fromPath('file', filePath));
    final streamed = await req.send().timeout(_requestTimeout);
    final resp = await http.Response.fromStream(streamed);
    return Map<String, dynamic>.from(_handleResponse(resp));
  }

  static Future<Map<String, dynamic>> getInspectionReport(int ticketId) async {
    return Map<String, dynamic>.from(await get('/inspection/ticket/$ticketId'));
  }

  static Future<List<dynamic>> getTickets({
    String? status,
    String? search,
    bool activeOnly = false,
  }) async {
    final params = <String>[];
    if (status != null && status.isNotEmpty) params.add('status_filter=${Uri.encodeComponent(status)}');
    if (search != null && search.trim().isNotEmpty) params.add('search=${Uri.encodeComponent(search.trim())}');
    if (activeOnly) params.add('active_only=true');
    final qs = params.isEmpty ? '' : '?${params.join('&')}';
    return List<dynamic>.from(await get('/tickets$qs'));
  }

  static Future<List<dynamic>> getTicketHistory({String? search}) async {
    final qs = (search != null && search.trim().isNotEmpty)
        ? '?search=${Uri.encodeComponent(search.trim())}'
        : '';
    return List<dynamic>.from(await get('/tickets/history$qs'));
  }

  static Future<Map<String, dynamic>> getTicketQr(String uuidOrId) async {
    return Map<String, dynamic>.from(await get('/tickets/$uuidOrId/qr'));
  }

  static Future<Map<String, dynamic>> sendTicketLink({
    required int ticketId,
    required String channel,
    String? phone,
  }) async {
    return Map<String, dynamic>.from(
      await post('/tickets/$ticketId/send-ticket', body: {
        'channel': channel,
        if (phone != null && phone.isNotEmpty) 'phone': phone,
      }),
    );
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

  // ---- Parking Zones & Slots ----
  static Future<List<dynamic>> getParkingZones() async {
    return List<dynamic>.from(await get('/parking/zones'));
  }

  static Future<Map<String, dynamic>> createParkingZone({
    required String code,
    required String name,
    required String floorLevel,
  }) async {
    return Map<String, dynamic>.from(
      await post('/parking/zones', body: {
        'code': code,
        'name': name,
        'floor_level': floorLevel,
      }),
    );
  }

  static Future<List<dynamic>> getParkingSlots({String? section, String? statusFilter}) async {
    final params = <String>[];
    if (section != null && section.isNotEmpty) params.add('section=${Uri.encodeComponent(section)}');
    if (statusFilter != null && statusFilter.isNotEmpty) params.add('status_filter=${Uri.encodeComponent(statusFilter)}');
    final qs = params.isEmpty ? '' : '?${params.join('&')}';
    return List<dynamic>.from(await get('/parking/slots$qs'));
  }

  static Future<Map<String, dynamic>> createParkingSlot({
    required String slotNumber,
    required String section,
    required String floorLevel,
    String slotType = 'Standard',
  }) async {
    return Map<String, dynamic>.from(
      await post('/parking/slots', body: {
        'slot_number': slotNumber,
        'section': section,
        'floor_level': floorLevel,
        'slot_type': slotType,
      }),
    );
  }

  static Future<Map<String, dynamic>> getParkingStats() async {
    return Map<String, dynamic>.from(await get('/parking/stats'));
  }

  static Future<Map<String, dynamic>> toggleSlotStatus(int slotId) async {
    return Map<String, dynamic>.from(await put('/parking/slots/$slotId/toggle-status'));
  }

  static Future<Map<String, dynamic>> deleteParkingSlot(int slotId) async {
    return Map<String, dynamic>.from(await delete('/parking/slots/$slotId'));
  }

  // ---- Retrieval & Handover ----
  static Future<List<dynamic>> getRetrievalQueue() async {
    return List<dynamic>.from(await get('/retrieval/queue'));
  }

  static Future<Map<String, dynamic>> updateRetrievalStatus(int requestId, String status) async {
    return Map<String, dynamic>.from(
      await put('/retrieval/$requestId/status?new_status=$status'),
    );
  }

  static Future<Map<String, dynamic>> completeHandover({
    required int requestId,
    required String method,
    required String code,
    String? notes,
  }) async {
    return Map<String, dynamic>.from(
      await post('/retrieval/$requestId/handover', body: {
        'verification_method': method,
        'verified_code': code,
        if (notes != null && notes.isNotEmpty) 'notes': notes,
      }),
    );
  }

  static Future<Map<String, dynamic>> completeDirectHandover({
    required int ticketId,
    required String method,
    required String code,
    String? notes,
  }) async {
    return Map<String, dynamic>.from(
      await post('/retrieval/ticket/$ticketId/handover', body: {
        'verification_method': method,
        'verified_code': code,
        if (notes != null && notes.isNotEmpty) 'notes': notes,
      }),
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

  static Future<List<dynamic>> getSecurityAlerts() async {
    return List<dynamic>.from(await get('/security/alerts'));
  }

  static Future<Map<String, dynamic>> resolveAlert(int alertId, String notes) async {
    return Map<String, dynamic>.from(
      await put('/security/alerts/$alertId/resolve', body: {'resolution_notes': notes}),
    );
  }

  // ---- Management Reports, Staff & Notifications ----
  static Future<Map<String, dynamic>> estimateRetrieval(Map<String, dynamic> features) async {
    return Map<String, dynamic>.from(await post('/predictions/estimate', body: features));
  }

  static Future<Map<String, dynamic>> getAdminKpis() async {
    return Map<String, dynamic>.from(await get('/admin/kpis'));
  }

  static Future<Map<String, dynamic>> getAdminReports(String period) async {
    return Map<String, dynamic>.from(await get('/admin/reports?period=$period'));
  }

  static Future<List<dynamic>> getAdminStaff() async {
    return List<dynamic>.from(await get('/admin/staff'));
  }

  static Future<Map<String, dynamic>> createAdminStaff({
    required String fullName,
    required String email,
    required String password,
    String? phoneNumber,
  }) async {
    return Map<String, dynamic>.from(
      await post('/admin/staff', body: {
        'full_name': fullName,
        'email': email,
        'password': password,
        'phone_number': phoneNumber,
      }),
    );
  }

  static Future<Map<String, dynamic>> updateAdminStaff(
    int staffId, {
    String? shiftStatus,
    bool? isActive,
  }) async {
    return Map<String, dynamic>.from(
      await put('/admin/staff/$staffId', body: {
        if (shiftStatus != null) 'shift_status': shiftStatus,
        if (isActive != null) 'is_active': isActive,
      }),
    );
  }

  static Future<List<dynamic>> getAdminHistory({String? search}) async {
    final qs = (search != null && search.trim().isNotEmpty)
        ? '?search=${Uri.encodeComponent(search.trim())}'
        : '';
    return List<dynamic>.from(await get('/admin/history$qs'));
  }

  static Future<Map<String, dynamic>> getNotificationsData() async {
    return Map<String, dynamic>.from(await get('/notifications'));
  }

  static Future<List<dynamic>> getNotifications() async {
    final data = await getNotificationsData();
    return List<dynamic>.from(data['notifications'] ?? []);
  }
}
