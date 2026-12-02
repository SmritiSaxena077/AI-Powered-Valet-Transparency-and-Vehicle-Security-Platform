import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../core/app_theme.dart';

class Vehicle3DViewer extends StatefulWidget {
  final String brand;
  final String model;
  final String colorName;
  final String vehicleType;
  final String licensePlate;

  const Vehicle3DViewer({
    super.key,
    required this.brand,
    required this.model,
    required this.colorName,
    required this.vehicleType,
    required this.licensePlate,
  });

  @override
  State<Vehicle3DViewer> createState() => _Vehicle3DViewerState();
}

class _Vehicle3DViewerState extends State<Vehicle3DViewer> {
  double _yaw = -0.58;   // Isometric 3/4 view default
  double _pitch = 0.26;

  void _snapTo(double yaw, double pitch) {
    setState(() {
      _yaw = yaw;
      _pitch = pitch;
    });
  }

  Color _resolveBodyColor(String raw) {
    final c = raw.toLowerCase();
    if (c.contains('white') || c.contains('pearl') || c.contains('ivory')) return const Color(0xFFE2E8F0);
    if (c.contains('black') || c.contains('obsidian') || c.contains('onyx')) return const Color(0xFF1E293B);
    if (c.contains('blue') || c.contains('navy') || c.contains('cyan')) return const Color(0xFF2563EB);
    if (c.contains('red') || c.contains('crimson') || c.contains('maroon')) return const Color(0xFFDC2626);
    if (c.contains('silver') || c.contains('grey') || c.contains('gray')) return const Color(0xFF94A3B8);
    if (c.contains('green') || c.contains('emerald')) return const Color(0xFF059669);
    if (c.contains('yellow') || c.contains('gold')) return const Color(0xFFD97706);
    if (c.contains('orange')) return const Color(0xFFEA580C);
    return const Color(0xFF3B82F6);
  }

  @override
  Widget build(BuildContext context) {
    final bodyColor = _resolveBodyColor(widget.colorName);
    final isSuv = widget.vehicleType.toLowerCase().contains('suv') ||
        widget.model.toLowerCase().contains('scorpio') ||
        widget.model.toLowerCase().contains('q7') ||
        widget.model.toLowerCase().contains('x5');

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppTheme.isDark(context) ? AppTheme.darkNavy : const Color(0xFFF8FAFC),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: AppTheme.borderCol(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.view_in_ar_rounded, size: 18, color: AppTheme.skyBlue),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  'Interactive 3D Body Preview • ${widget.brand} ${widget.model}',
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w800),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: bodyColor.withValues(alpha: 0.2),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: bodyColor),
                ),
                child: Text(
                  widget.colorName,
                  style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          GestureDetector(
            onPanUpdate: (d) {
              setState(() {
                _yaw += d.delta.dx * 0.012;
                _pitch = (_pitch + d.delta.dy * 0.008).clamp(-0.15, 0.72);
              });
            },
            child: Container(
              height: 175,
              width: double.infinity,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(14),
                gradient: RadialGradient(
                  colors: AppTheme.isDark(context)
                      ? [const Color(0xFF172554), const Color(0xFF070D1A)]
                      : [const Color(0xFFE0F2FE), const Color(0xFFF1F5F9)],
                ),
              ),
              child: CustomPaint(
                painter: _Car3DPainter(
                  yaw: _yaw,
                  pitch: _pitch,
                  bodyColor: bodyColor,
                  isSuv: isSuv,
                  plate: widget.licensePlate,
                ),
              ),
            ),
          ),
          const SizedBox(height: 8),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                _viewBtn('3/4 View', () => _snapTo(-0.58, 0.26)),
                _viewBtn('Front', () => _snapTo(0.0, 0.16)),
                _viewBtn('Rear', () => _snapTo(math.pi, 0.16)),
                _viewBtn('Left', () => _snapTo(-math.pi / 2, 0.14)),
                _viewBtn('Right', () => _snapTo(math.pi / 2, 0.14)),
              ],
            ),
          ),
          const SizedBox(height: 6),
          Text(
            'Representative 3D chassis colored for ${widget.colorName} ${widget.vehicleType}. Drag to rotate 360°.',
            style: TextStyle(fontSize: 10.5, color: AppTheme.mutedCol(context)),
          ),
        ],
      ),
    );
  }

  Widget _viewBtn(String label, VoidCallback onTap) {
    return Padding(
      padding: const EdgeInsets.only(right: 6),
      child: OutlinedButton(
        style: OutlinedButton.styleFrom(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
          minimumSize: Size.zero,
          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
        ),
        onPressed: onTap,
        child: Text(label, style: const TextStyle(fontSize: 11)),
      ),
    );
  }
}

class _Vec3 {
  final double x, y, z;
  const _Vec3(this.x, this.y, this.z);
}

class _Face {
  final List<int> indices;
  final Color color;
  final double depth;
  _Face(this.indices, this.color, this.depth);
}

class _Car3DPainter extends CustomPainter {
  final double yaw;
  final double pitch;
  final Color bodyColor;
  final bool isSuv;
  final String plate;

  _Car3DPainter({
    required this.yaw,
    required this.pitch,
    required this.bodyColor,
    required this.isSuv,
    required this.plate,
  });

  _Vec3 _rotate(_Vec3 p) {
    final cy = math.cos(yaw);
    final sy = math.sin(yaw);
    final x1 = p.x * cy - p.z * sy;
    final z1 = p.x * sy + p.z * cy;

    final cp = math.cos(pitch);
    final sp = math.sin(pitch);
    final y2 = p.y * cp - z1 * sp;
    final z2 = p.y * sp + z1 * cp;
    return _Vec3(x1, y2, z2);
  }

  Offset _project(_Vec3 p, Size size) {
    const camDist = 6.2;
    final scale = (size.height * 0.85) / (camDist - p.z * 0.45);
    return Offset(size.width / 2 + p.x * scale, size.height / 2 + 12 - p.y * scale);
  }

  @override
  void paint(Canvas canvas, Size size) {
    // Ground turntable ring
    final ringPaint = Paint()
      ..color = AppTheme.skyBlue.withValues(alpha: 0.25)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.5;
    canvas.drawOval(
      Rect.fromCenter(center: Offset(size.width / 2, size.height * 0.74), width: size.width * 0.68, height: 34),
      ringPaint,
    );

    final cabinH = isSuv ? 1.15 : 0.95;
    final hoodH = isSuv ? 0.52 : 0.42;
    final rearTopZ = isSuv ? -1.45 : -1.15;

    // 3D Car vertices: lower body + cabin prism
    final rawVerts = <_Vec3>[
      // Lower chassis bottom (0..3)
      const _Vec3(-0.92, -0.35, 1.85),   // 0 FL bottom
      const _Vec3(0.92, -0.35, 1.85),    // 1 FR bottom
      const _Vec3(0.92, -0.35, -1.85),   // 2 RR bottom
      const _Vec3(-0.92, -0.35, -1.85),  // 3 RL bottom
      // Lower chassis beltline (4..7)
      _Vec3(-0.90, hoodH, 1.78),         // 4 FL belt
      _Vec3(0.90, hoodH, 1.78),          // 5 FR belt
      _Vec3(0.90, hoodH + 0.08, -1.80),  // 6 RR belt
      _Vec3(-0.90, hoodH + 0.08, -1.80), // 7 RL belt
      // Cabin base (8..11)
      _Vec3(-0.76, hoodH + 0.02, 0.72),  // 8 front glass bottom L
      _Vec3(0.76, hoodH + 0.02, 0.72),   // 9 front glass bottom R
      _Vec3(0.76, hoodH + 0.08, rearTopZ - 0.25), // 10 rear glass bottom R
      _Vec3(-0.76, hoodH + 0.08, rearTopZ - 0.25),// 11 rear glass bottom L
      // Cabin roof (12..15)
      _Vec3(-0.68, cabinH, 0.20),        // 12 roof FL
      _Vec3(0.68, cabinH, 0.20),         // 13 roof FR
      _Vec3(0.68, cabinH, rearTopZ),     // 14 roof RR
      _Vec3(-0.68, cabinH, rearTopZ),    // 15 roof RL
    ];

    final rot = rawVerts.map(_rotate).toList();
    final pts = rot.map((v) => _project(v, size)).toList();

    final shadeDark = Color.lerp(bodyColor, Colors.black, 0.35)!;
    final shadeMid = Color.lerp(bodyColor, Colors.black, 0.14)!;
    final shadeTop = Color.lerp(bodyColor, Colors.white, 0.16)!;
    const glassCol = Color(0xFF0F172A);

    final defs = <(List<int>, Color)>[
      // Lower chassis sides
      ([0, 1, 5, 4], shadeMid),   // Front bumper
      ([2, 3, 7, 6], shadeDark),  // Rear bumper
      ([1, 2, 6, 5], bodyColor),  // Right flank
      ([3, 0, 4, 7], shadeMid),   // Left flank
      ([4, 5, 9, 8], shadeTop),   // Hood
      ([11, 10, 6, 7], shadeTop), // Trunk
      // Cabin glass & roof
      ([8, 9, 13, 12], glassCol),   // Windshield
      ([10, 11, 15, 14], glassCol), // Rear window
      ([9, 10, 14, 13], glassCol),  // Right windows
      ([11, 8, 12, 15], glassCol),  // Left windows
      ([12, 13, 14, 15], shadeTop), // Roof
    ];

    final faces = <_Face>[];
    for (final (idx, col) in defs) {
      final avgZ = idx.fold<double>(0.0, (s, i) => s + rot[i].z) / idx.length;
      faces.add(_Face(idx, col, avgZ));
    }
    faces.sort((a, b) => a.depth.compareTo(b.depth));

    final strokePaint = Paint()
      ..color = Colors.white.withValues(alpha: 0.28)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.0;

    for (final f in faces) {
      final path = Path()..moveTo(pts[f.indices.first].dx, pts[f.indices.first].dy);
      for (int i = 1; i < f.indices.length; i++) {
        path.lineTo(pts[f.indices[i]].dx, pts[f.indices[i]].dy);
      }
      path.close();
      canvas.drawPath(path, Paint()..color = f.color);
      canvas.drawPath(path, strokePaint);
    }

    // 4 wheels rendered at depth
    const wheelCenters = [
      _Vec3(-0.92, -0.30, 1.12),
      _Vec3(0.92, -0.30, 1.12),
      _Vec3(-0.92, -0.30, -1.12),
      _Vec3(0.92, -0.30, -1.12),
    ];
    for (final wc in wheelCenters) {
      final rw = _rotate(wc);
      final pw = _project(rw, size);
      canvas.drawCircle(pw, 12.5, Paint()..color = const Color(0xFF090D16));
      canvas.drawCircle(pw, 6.2, Paint()..color = const Color(0xFFCBD5E1));
    }
  }

  @override
  bool shouldRepaint(covariant _Car3DPainter old) =>
      old.yaw != yaw || old.pitch != pitch || old.bodyColor != bodyColor || old.isSuv != isSuv;
}
