import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../core/api_config.dart';
import '../core/app_theme.dart';

class _PartMarkerState {
  final String partName;
  final String status; // possible_new, existing, clean, uncertain
  final String verdictLabel;
  final String? damageType;
  final double? confidence;
  final String? entryImageUrl;
  final String? exitImageUrl;
  final String? summary;

  const _PartMarkerState({
    required this.partName,
    required this.status,
    required this.verdictLabel,
    this.damageType,
    this.confidence,
    this.entryImageUrl,
    this.exitImageUrl,
    this.summary,
  });

  Color get color {
    switch (status) {
      case 'possible_new':
        return const Color(0xFFEF4444); // Red
      case 'existing':
        return const Color(0xFFF59E0B); // Orange
      case 'clean':
        return const Color(0xFF10B981); // Green
      default:
        return const Color(0xFF94A3B8); // Grey
    }
  }
}

class Vehicle3DViewer extends StatefulWidget {
  final String brand;
  final String model;
  final String colorName;
  final String vehicleType;
  final String licensePlate;
  final Map<String, dynamic>? inspectionData;

  const Vehicle3DViewer({
    super.key,
    required this.brand,
    required this.model,
    required this.colorName,
    required this.vehicleType,
    required this.licensePlate,
    this.inspectionData,
  });

  @override
  State<Vehicle3DViewer> createState() => _Vehicle3DViewerState();
}

class _Vehicle3DViewerState extends State<Vehicle3DViewer> {
  double _yaw = -0.58; // Isometric 3/4 view default
  double _pitch = 0.26;
  Size _canvasSize = const Size(320, 185);

  static const List<String> _all16Parts = [
    'Front bumper',
    'Rear bumper',
    'Left front door',
    'Left rear door',
    'Right front door',
    'Right rear door',
    'Bonnet',
    'Roof',
    'Windshield',
    'Rear windshield',
    'Left mirror',
    'Right mirror',
    'Front-left wheel',
    'Front-right wheel',
    'Rear-left wheel',
    'Rear-right wheel',
  ];

  static const Map<String, List<String>> _angleToParts = {
    'front': ['Front bumper', 'Bonnet', 'Windshield', 'Left mirror', 'Right mirror', 'Roof'],
    'rear': ['Rear bumper', 'Rear windshield', 'Roof'],
    'left': ['Left front door', 'Left rear door', 'Left mirror', 'Front-left wheel', 'Rear-left wheel'],
    'right': ['Right front door', 'Right rear door', 'Right mirror', 'Front-right wheel', 'Rear-right wheel'],
    'bonnet_windshield': ['Bonnet', 'Windshield', 'Roof'],
    'wheels_tyres': ['Front-left wheel', 'Front-right wheel', 'Rear-left wheel', 'Rear-right wheel'],
  };

  void _snapTo(double yaw, double pitch) {
    setState(() {
      _yaw = yaw;
      _pitch = pitch;
    });
  }

  String _resolveUrl(dynamic raw) {
    final s = (raw ?? '').toString().trim();
    if (s.isEmpty) return '';
    if (s.startsWith('http://') || s.startsWith('https://')) return s;
    final base = ApiConfig.baseUrl;
    final origin = base.endsWith('/api') ? base.substring(0, base.length - 4) : base;
    return s.startsWith('/') ? '$origin$s' : '$origin/$s';
  }

  List<_PartMarkerState> _buildPartStates() {
    final insp = widget.inspectionData;
    final beforePhotos = (insp?['before_parking_photos'] as List<dynamic>?) ?? [];
    final afterPhotos = (insp?['after_handover_photos'] as List<dynamic>?) ?? [];
    final damages = (insp?['damage_reports'] as List<dynamic>?) ?? [];

    final entryByAngle = <String, String>{};
    for (final raw in beforePhotos) {
      final m = raw as Map<String, dynamic>;
      entryByAngle[(m['angle'] ?? 'front').toString()] = _resolveUrl(m['url'] ?? m['file_path']);
    }
    final exitByAngle = <String, String>{};
    for (final raw in afterPhotos) {
      final m = raw as Map<String, dynamic>;
      exitByAngle[(m['angle'] ?? 'front').toString()] = _resolveUrl(m['url'] ?? m['file_path']);
    }

    final inspectedParts = <String, (String?, String?)>{};
    for (final entry in _angleToParts.entries) {
      final ang = entry.key;
      final eUrl = entryByAngle[ang];
      final xUrl = exitByAngle[ang];
      if (eUrl != null || xUrl != null) {
        for (final p in entry.value) {
          inspectedParts.putIfAbsent(p, () => (eUrl, xUrl));
        }
      }
    }

    return _all16Parts.map((part) {
      final partDamages = damages
          .cast<Map<String, dynamic>>()
          .where((d) => (d['vehicle_part'] ?? '').toString().split('\u2013').first.trim().toLowerCase() == part.toLowerCase())
          .toList();

      final photoPair = inspectedParts[part];
      if (partDamages.isNotEmpty) {
        Map<String, dynamic>? chosen;
        String chosenStatus = 'existing';
        String chosenVerdict = 'PRE-EXISTING DAMAGE';

        for (final d in partDamages) {
          final cls = (d['classification_status'] ?? '').toString().toUpperCase();
          final isNew = d['is_new_damage'] == true || (cls.contains('NEW DAMAGE') && !cls.contains('NO NEW DAMAGE'));
          if (isNew) {
            chosen = d;
            chosenStatus = 'possible_new';
            chosenVerdict = (d['classification_status'] ?? 'NEW DAMAGE DETECTED').toString();
            break;
          }
        }
        if (chosen == null) {
          for (final d in partDamages) {
            final cls = (d['classification_status'] ?? '').toString().toUpperCase();
            if (cls.contains('UNCERTAIN') || cls.contains('INCONCLUSIVE')) {
              chosen = d;
              chosenStatus = 'uncertain';
              chosenVerdict = (d['classification_status'] ?? 'INCONCLUSIVE \u2013 MANUAL REVIEW REQUIRED').toString();
              break;
            }
          }
        }
        chosen ??= partDamages.first;
        if (chosenStatus == 'existing') {
          chosenVerdict = (chosen['classification_status'] ?? 'EXISTING DAMAGE').toString();
        }
        final ang = (chosen['angle'] ?? 'front').toString();
        return _PartMarkerState(
          partName: part,
          status: chosenStatus,
          verdictLabel: chosenVerdict,
          damageType: (chosen['damage_type'] ?? 'damage').toString(),
          confidence: ((chosen['confidence_score'] ?? 0.0) as num).toDouble(),
          entryImageUrl: entryByAngle[ang] ?? photoPair?.$1,
          exitImageUrl: exitByAngle[ang] ?? photoPair?.$2,
          summary: chosen['summary']?.toString(),
        );
      }

      if (photoPair != null && photoPair.$1 != null && photoPair.$2 != null) {
        return _PartMarkerState(
          partName: part,
          status: 'clean',
          verdictLabel: 'NO NEW DAMAGE DETECTED',
          entryImageUrl: photoPair.$1,
          exitImageUrl: photoPair.$2,
          summary: 'ENTRY and EXIT photographs verified clear on $part.',
        );
      }

      if (photoPair != null && photoPair.$1 != null) {
        return _PartMarkerState(
          partName: part,
          status: 'uncertain',
          verdictLabel: 'AWAITING EXIT PHOTOGRAPH',
          entryImageUrl: photoPair.$1,
          exitImageUrl: null,
          summary: 'ENTRY photo captured; capture matching EXIT angle to complete comparison.',
        );
      }

      return _PartMarkerState(
        partName: part,
        status: 'uncertain',
        verdictLabel: 'UNINSPECTED AREA',
        summary: 'No inspection photograph captured for this body part yet.',
      );
    }).toList();
  }

  void _showPartDetailModal(_PartMarkerState m) {
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppTheme.cardBg(ctx),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(18),
          side: BorderSide(color: m.color.withValues(alpha: 0.6)),
        ),
        title: Row(
          children: [
            Container(
              width: 12,
              height: 12,
              decoration: BoxDecoration(color: m.color, shape: BoxShape.circle),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: Text(m.partName, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
            ),
          ],
        ),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: m.color.withValues(alpha: 0.16),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(
                  'Comparison Result: ${m.verdictLabel}',
                  style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w800, color: m.color),
                ),
              ),
              const SizedBox(height: 10),
              Text('Vehicle Part: ${m.partName}', style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
              Text(
                'Damage Type: ${m.damageType != null ? m.damageType!.replaceAll('_', ' ').toUpperCase() : 'NONE DETECTED'}',
                style: const TextStyle(fontSize: 12.5),
              ),
              if (m.confidence != null)
                Text(
                  'AI Confidence: ${(m.confidence! * 100).toStringAsFixed(1)}%',
                  style: const TextStyle(fontSize: 12.5, color: AppTheme.skyBlue, fontWeight: FontWeight.w700),
                ),
              if (m.summary != null && m.summary!.isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(m.summary!, style: TextStyle(fontSize: 11.5, color: AppTheme.secondaryText(ctx))),
              ],
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(child: _evidencePhotoTile(ctx, 'ENTRY PHOTO', m.entryImageUrl)),
                  const SizedBox(width: 8),
                  Expanded(child: _evidencePhotoTile(ctx, 'EXIT PHOTO', m.exitImageUrl)),
                ],
              ),
            ],
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Close')),
        ],
      ),
    );
  }

  Widget _evidencePhotoTile(BuildContext ctx, String label, String? url) {
    return Container(
      padding: const EdgeInsets.all(6),
      decoration: BoxDecoration(
        color: AppTheme.elevatedBg(ctx).withValues(alpha: 0.4),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppTheme.borderCol(ctx)),
      ),
      child: Column(
        children: [
          Text(label, style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w800)),
          const SizedBox(height: 6),
          SizedBox(
            height: 76,
            width: double.infinity,
            child: (url != null && url.isNotEmpty)
                ? ClipRRect(
                    borderRadius: BorderRadius.circular(6),
                    child: Image.network(
                      url,
                      fit: BoxFit.cover,
                      errorBuilder: (_, __, ___) => const Center(child: Icon(Icons.broken_image_outlined, size: 22)),
                    ),
                  )
                : const Center(child: Icon(Icons.no_photography_outlined, size: 22, color: AppTheme.textMuted)),
          ),
        ],
      ),
    );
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
    final markers = widget.inspectionData != null ? _buildPartStates() : <_PartMarkerState>[];
    final notableMarkers = markers.where((m) => m.status == 'possible_new' || m.status == 'existing').toList();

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
          LayoutBuilder(
            builder: (_, constraints) {
              _canvasSize = Size(constraints.maxWidth, 185);
              return GestureDetector(
                onPanUpdate: (d) {
                  setState(() {
                    _yaw += d.delta.dx * 0.012;
                    _pitch = (_pitch + d.delta.dy * 0.008).clamp(-0.15, 0.72);
                  });
                },
                onTapUp: (details) {
                  if (markers.isEmpty) return;
                  final painter = _Car3DPainter(
                    yaw: _yaw,
                    pitch: _pitch,
                    bodyColor: bodyColor,
                    isSuv: isSuv,
                    plate: widget.licensePlate,
                    markers: markers,
                  );
                  final hit = painter.hitTestMarker(details.localPosition, _canvasSize);
                  if (hit != null) {
                    _showPartDetailModal(hit);
                  }
                },
                child: Container(
                  height: 185,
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
                      markers: markers,
                    ),
                  ),
                ),
              );
            },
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
          if (markers.isNotEmpty) ...[
            const SizedBox(height: 8),
            Wrap(
              spacing: 10,
              runSpacing: 4,
              children: const [
                _LegendDot(color: Color(0xFFEF4444), label: 'New Damage'),
                _LegendDot(color: Color(0xFFF59E0B), label: 'Existing'),
                _LegendDot(color: Color(0xFF10B981), label: 'Clean'),
                _LegendDot(color: Color(0xFF94A3B8), label: 'Uninspected / Uncertain'),
              ],
            ),
            if (notableMarkers.isNotEmpty) ...[
              const SizedBox(height: 8),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: notableMarkers
                    .map(
                      (m) => ActionChip(
                        avatar: Icon(Icons.circle, size: 11, color: m.color),
                        label: Text(
                          '${m.partName}: ${(m.damageType ?? '').replaceAll('_', ' ')}',
                          style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700),
                        ),
                        onPressed: () => _showPartDetailModal(m),
                      ),
                    )
                    .toList(),
              ),
            ],
          ],
          const SizedBox(height: 6),
          Text(
            markers.isNotEmpty
                ? 'Drag to rotate 360°. Tap any colored 3D marker or badge to inspect ENTRY vs EXIT proof.'
                : 'Representative 3D chassis colored for ${widget.colorName} ${widget.vehicleType}. Drag to rotate 360°.',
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

class _LegendDot extends StatelessWidget {
  final Color color;
  final String label;
  const _LegendDot({required this.color, required this.label});

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(width: 8, height: 8, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
        const SizedBox(width: 4),
        Text(label, style: TextStyle(fontSize: 10, color: AppTheme.mutedCol(context))),
      ],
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
  final List<_PartMarkerState> markers;

  _Car3DPainter({
    required this.yaw,
    required this.pitch,
    required this.bodyColor,
    required this.isSuv,
    required this.plate,
    this.markers = const [],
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

  _Vec3 _partAnchor3D(String partName) {
    final cabinH = isSuv ? 1.15 : 0.95;
    final hoodH = isSuv ? 0.52 : 0.42;
    final rearTopZ = isSuv ? -1.45 : -1.15;

    switch (partName) {
      case 'Front bumper':
        return const _Vec3(0.0, 0.05, 1.88);
      case 'Rear bumper':
        return const _Vec3(0.0, 0.08, -1.88);
      case 'Bonnet':
        return _Vec3(0.0, hoodH + 0.06, 1.28);
      case 'Windshield':
        return _Vec3(0.0, (hoodH + cabinH) * 0.55, 0.46);
      case 'Roof':
        return _Vec3(0.0, cabinH + 0.05, -0.45);
      case 'Rear windshield':
        return _Vec3(0.0, (hoodH + cabinH) * 0.55, rearTopZ - 0.14);
      case 'Left front door':
        return _Vec3(-0.94, 0.25, 0.35);
      case 'Left rear door':
        return _Vec3(-0.94, 0.25, -0.55);
      case 'Right front door':
        return _Vec3(0.94, 0.25, 0.35);
      case 'Right rear door':
        return _Vec3(0.94, 0.25, -0.55);
      case 'Left mirror':
        return _Vec3(-0.96, hoodH + 0.14, 0.65);
      case 'Right mirror':
        return _Vec3(0.96, hoodH + 0.14, 0.65);
      case 'Front-left wheel':
        return const _Vec3(-0.95, -0.28, 1.12);
      case 'Front-right wheel':
        return const _Vec3(0.95, -0.28, 1.12);
      case 'Rear-left wheel':
        return const _Vec3(-0.95, -0.28, -1.12);
      case 'Rear-right wheel':
        return const _Vec3(0.95, -0.28, -1.12);
      default:
        return const _Vec3(0.0, 0.3, 0.0);
    }
  }

  _PartMarkerState? hitTestMarker(Offset tapPos, Size size) {
    _PartMarkerState? best;
    double bestDist = 22.0;
    for (final m in markers) {
      final rot = _rotate(_partAnchor3D(m.partName));
      final pt = _project(rot, size);
      final d = (pt - tapPos).distance;
      if (d <= bestDist) {
        bestDist = d;
        best = m;
      }
    }
    return best;
  }

  @override
  void paint(Canvas canvas, Size size) {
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

    final rawVerts = <_Vec3>[
      const _Vec3(-0.92, -0.35, 1.85),
      const _Vec3(0.92, -0.35, 1.85),
      const _Vec3(0.92, -0.35, -1.85),
      const _Vec3(-0.92, -0.35, -1.85),
      _Vec3(-0.90, hoodH, 1.78),
      _Vec3(0.90, hoodH, 1.78),
      _Vec3(0.90, hoodH + 0.08, -1.80),
      _Vec3(-0.90, hoodH + 0.08, -1.80),
      _Vec3(-0.76, hoodH + 0.02, 0.72),
      _Vec3(0.76, hoodH + 0.02, 0.72),
      _Vec3(0.76, hoodH + 0.08, rearTopZ - 0.25),
      _Vec3(-0.76, hoodH + 0.08, rearTopZ - 0.25),
      _Vec3(-0.68, cabinH, 0.20),
      _Vec3(0.68, cabinH, 0.20),
      _Vec3(0.68, cabinH, rearTopZ),
      _Vec3(-0.68, cabinH, rearTopZ),
    ];

    final rot = rawVerts.map(_rotate).toList();
    final pts = rot.map((v) => _project(v, size)).toList();

    final shadeDark = Color.lerp(bodyColor, Colors.black, 0.35)!;
    final shadeMid = Color.lerp(bodyColor, Colors.black, 0.14)!;
    final shadeTop = Color.lerp(bodyColor, Colors.white, 0.16)!;
    const glassCol = Color(0xFF0F172A);

    final defs = <(List<int>, Color)>[
      ([0, 1, 5, 4], shadeMid),
      ([2, 3, 7, 6], shadeDark),
      ([1, 2, 6, 5], bodyColor),
      ([3, 0, 4, 7], shadeMid),
      ([4, 5, 9, 8], shadeTop),
      ([11, 10, 6, 7], shadeTop),
      ([8, 9, 13, 12], glassCol),
      ([10, 11, 15, 14], glassCol),
      ([9, 10, 14, 13], glassCol),
      ([11, 8, 12, 15], glassCol),
      ([12, 13, 14, 15], shadeTop),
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

    // Draw Phase 5 3D Damage Markers sorted back-to-front by Z depth
    if (markers.isNotEmpty) {
      final projected = markers.map((m) {
        final r = _rotate(_partAnchor3D(m.partName));
        return (marker: m, depth: r.z, pos: _project(r, size));
      }).toList()
        ..sort((a, b) => a.depth.compareTo(b.depth));

      for (final item in projected) {
        final col = item.marker.color;
        final isPriority = item.marker.status == 'possible_new' || item.marker.status == 'existing';
        final radius = isPriority ? 6.5 : 4.2;
        if (isPriority) {
          canvas.drawCircle(item.pos, radius + 4.5, Paint()..color = col.withValues(alpha: 0.32));
        }
        canvas.drawCircle(item.pos, radius + 1.4, Paint()..color = Colors.white);
        canvas.drawCircle(item.pos, radius, Paint()..color = col);
      }
    }
  }

  @override
  bool shouldRepaint(covariant _Car3DPainter old) =>
      old.yaw != yaw || old.pitch != pitch || old.bodyColor != bodyColor || old.isSuv != isSuv || old.markers != markers;
}
