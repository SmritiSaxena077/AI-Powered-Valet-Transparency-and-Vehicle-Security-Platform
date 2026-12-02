import 'package:flutter/material.dart';

class AppTheme {
  // Professional Dark Navy & Blue Operations Palette
  static const Color bgCanvas = Color(0xFF070D1A);
  static const Color darkNavy = Color(0xFF0B1325);
  static const Color surfaceCard = Color(0xFF111A2E);
  static const Color surfaceElevated = Color(0xFF18243E);
  static const Color borderNavy = Color(0xFF233354);

  static const Color electricBlue = Color(0xFF2563EB);
  static const Color skyBlue = Color(0xFF38BDF8);
  static const Color softBlueTint = Color(0xFF1D355E);

  // Status Colors
  static const Color emeraldGreen = Color(0xFF10B981);
  static const Color amberWarning = Color(0xFFF59E0B);
  static const Color alertCoral = Color(0xFFEF4444);

  // Typography Colors
  static const Color textPrimary = Color(0xFFF8FAFC);
  static const Color textSecondary = Color(0xFFCBD5E1);
  static const Color textMuted = Color(0xFF94A3B8);

  // Gradients
  static const LinearGradient pageBackgroundGradient = LinearGradient(
    begin: Alignment.topCenter,
    end: Alignment.bottomCenter,
    colors: [
      Color(0xFF0B152B),
      Color(0xFF070D1A),
    ],
  );

  static const LinearGradient heroCardGradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: [
      Color(0xFF172554),
      Color(0xFF111A2E),
    ],
  );

  static List<BoxShadow> get cardShadow => [
        BoxShadow(
          color: Colors.black.withValues(alpha: 0.28),
          blurRadius: 16,
          offset: const Offset(0, 6),
        ),
      ];

  static Color statusColor(String status) {
    switch (status.toLowerCase()) {
      case 'parked':
      case 'checked_in':
      case 'available':
      case 'active':
        return emeraldGreen;
      case 'retrieval_requested':
      case 'queued':
        return amberWarning;
      case 'in_retrieval':
      case 'preparing':
      case 'fetching':
      case 'assigned':
        return skyBlue;
      case 'ready_for_pickup':
      case 'ready':
        return const Color(0xFF34D399);
      case 'completed':
      case 'delivered':
        return const Color(0xFF818CF8);
      case 'occupied':
      case 'maintenance':
        return alertCoral;
      default:
        return textMuted;
    }
  }

  static String statusLabel(String status) {
    switch (status.toLowerCase()) {
      case 'parked':
        return 'PARKED';
      case 'checked_in':
        return 'CHECKED IN';
      case 'retrieval_requested':
      case 'queued':
        return 'PICKUP REQUESTED';
      case 'in_retrieval':
      case 'preparing':
      case 'fetching':
      case 'assigned':
        return 'PREPARING';
      case 'ready_for_pickup':
      case 'ready':
        return 'READY FOR PICKUP';
      case 'completed':
      case 'delivered':
        return 'HANDED OVER';
      default:
        return status.toUpperCase();
    }
  }

  static ThemeData get navyTheme {
    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.dark,
      scaffoldBackgroundColor: bgCanvas,
      primaryColor: electricBlue,
      colorScheme: const ColorScheme.dark(
        primary: electricBlue,
        secondary: skyBlue,
        surface: surfaceCard,
        onPrimary: Colors.white,
        onSurface: textPrimary,
      ),
      fontFamily: 'Roboto',
      appBarTheme: const AppBarTheme(
        backgroundColor: darkNavy,
        elevation: 0,
        centerTitle: false,
        iconTheme: IconThemeData(color: textPrimary),
        titleTextStyle: TextStyle(
          color: textPrimary,
          fontSize: 18,
          fontWeight: FontWeight.w700,
        ),
      ),
      cardTheme: CardThemeData(
        color: surfaceCard,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(18),
          side: const BorderSide(color: borderNavy, width: 1),
        ),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: electricBlue,
          foregroundColor: Colors.white,
          elevation: 0,
          padding: const EdgeInsets.symmetric(vertical: 15, horizontal: 20),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
          ),
          textStyle: const TextStyle(
            fontSize: 15,
            fontWeight: FontWeight.w700,
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: skyBlue,
          side: const BorderSide(color: borderNavy),
          padding: const EdgeInsets.symmetric(vertical: 13, horizontal: 16),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
          ),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: darkNavy,
        contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 15),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: borderNavy),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: borderNavy),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: skyBlue, width: 1.5),
        ),
        hintStyle: const TextStyle(color: textMuted, fontSize: 14),
        labelStyle: const TextStyle(color: textMuted, fontSize: 14),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: darkNavy,
        indicatorColor: electricBlue.withValues(alpha: 0.24),
        labelTextStyle: WidgetStateProperty.resolveWith(
          (states) => TextStyle(
            fontSize: 11,
            fontWeight: states.contains(WidgetState.selected) ? FontWeight.w700 : FontWeight.w500,
            color: states.contains(WidgetState.selected) ? skyBlue : textMuted,
          ),
        ),
        iconTheme: WidgetStateProperty.resolveWith(
          (states) => IconThemeData(
            color: states.contains(WidgetState.selected) ? skyBlue : textMuted,
          ),
        ),
      ),
    );
  }
}
