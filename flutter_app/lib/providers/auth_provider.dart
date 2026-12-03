import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../services/api_service.dart';

class AuthUser {
  final int userId;
  final String fullName;
  final String email;
  final String role;
  final String accountStatus;
  final String? employeeId;

  AuthUser({
    required this.userId,
    required this.fullName,
    required this.email,
    required this.role,
    this.accountStatus = 'active',
    this.employeeId,
  });

  factory AuthUser.fromJson(Map<String, dynamic> json) {
    return AuthUser(
      userId: json['user_id'] ?? 0,
      fullName: json['full_name'] ?? '',
      email: json['email'] ?? '',
      role: json['role'] ?? 'valet_staff',
      accountStatus: (json['account_status'] ?? 'active').toString(),
      employeeId: json['employee_id']?.toString(),
    );
  }

  Map<String, dynamic> toJson() => {
        'user_id': userId,
        'full_name': fullName,
        'email': email,
        'role': role,
        'account_status': accountStatus,
        if (employeeId != null) 'employee_id': employeeId,
      };
}

class AuthProvider extends ChangeNotifier {
  static const _tokenKey = 'valet_token';
  static const _userKey = 'valet_user';
  static const _onboardingKey = 'valet_onboarding_done';

  AuthUser? _user;
  String? _token;
  bool _isLoading = false;
  bool _initialized = false;
  bool _onboardingComplete = false;

  AuthUser? get user => _user;
  String? get token => _token;
  bool get isLoading => _isLoading;

  static bool isAdminRole(String role) => role == 'super_admin' || role == 'admin';

  bool get isStaffOrAdmin =>
      _user != null && (_user!.role == 'valet_staff' || isAdminRole(_user!.role));
  bool get isAuthenticated => _token != null && isStaffOrAdmin;
  bool get isAdmin => _user != null && isAdminRole(_user!.role);
  bool get isStaff => _user?.role == 'valet_staff';
  bool get initialized => _initialized;
  bool get onboardingComplete => _onboardingComplete;

  Future<void> loadSession() async {
    ApiService.onUnauthorized = () => logout();
    final prefs = await SharedPreferences.getInstance();
    _onboardingComplete = prefs.getBool(_onboardingKey) ?? false;
    final savedToken = prefs.getString(_tokenKey);
    final savedUser = prefs.getString(_userKey);
    if (savedToken != null && savedUser != null) {
      final parsed = AuthUser.fromJson(jsonDecode(savedUser));
      if (parsed.role == 'valet_staff' || isAdminRole(parsed.role)) {
        _token = savedToken;
        _user = parsed;
        ApiService.setToken(_token);
      } else {
        await prefs.remove(_tokenKey);
        await prefs.remove(_userKey);
      }
    }
    _initialized = true;
    notifyListeners();
  }

  Future<void> completeOnboarding() async {
    _onboardingComplete = true;
    notifyListeners();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_onboardingKey, true);
  }

  Future<void> login(String email, String password, {String? portal}) async {
    _isLoading = true;
    notifyListeners();
    try {
      final res = await ApiService.login(email, password, portal: portal);
      final role = (res['role'] ?? '').toString();
      if (role != 'valet_staff' && !isAdminRole(role)) {
        throw Exception('Access restricted to authorized Valet Staff and Super Admin.');
      }
      await _saveSession(res);
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  Future<Map<String, dynamic>> registerValetStaff({
    required String fullName,
    required String email,
    required String phone,
    required String employeeId,
    required String password,
    required String confirmPassword,
  }) async {
    _isLoading = true;
    notifyListeners();
    try {
      final res = await ApiService.registerStaff(
        fullName: fullName,
        email: email,
        phone: phone,
        employeeId: employeeId,
        password: password,
        confirmPassword: confirmPassword,
      );
      if (res['access_token'] != null && res['access_token'].toString().isNotEmpty) {
        await _saveSession(res);
      }
      return res;
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  Future<void> _saveSession(Map<String, dynamic> res) async {
    _token = res['access_token'];
    _user = AuthUser.fromJson(res);
    ApiService.setToken(_token);

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_tokenKey, _token!);
    await prefs.setString(_userKey, jsonEncode(_user!.toJson()));
  }

  Future<void> logout() async {
    _token = null;
    _user = null;
    ApiService.setToken(null);
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_tokenKey);
    await prefs.remove(_userKey);
    notifyListeners();
  }
}
