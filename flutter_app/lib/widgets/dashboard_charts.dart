import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../core/app_theme.dart';

/// Smooth Area Line Chart matching the dark-navy analytics aesthetic (real Supabase data only)
class SpotActivityAreaChart extends StatelessWidget {
  final List<dynamic> series;
  const SpotActivityAreaChart({super.key, required this.series});

  @override
  Widget build(BuildContext context) {
    final points = series.map((raw) {
      final m = raw as Map<String, dynamic>;
      return (
        day: (m['day'] ?? '').toString(),
        val: ((m['checkins'] ?? 0) as num).toDouble(),
      );
    }).toList();

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTheme.cardBg(context),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: AppTheme.borderCol(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text('Check-In Activity (7 Days)', style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w800)),
              Icon(Icons.show_chart_rounded, color: AppTheme.skyBlue, size: 18),
            ],
          ),
          const SizedBox(height: 4),
          Text('Real database vehicle check-ins per day', style: TextStyle(fontSize: 11, color: AppTheme.mutedCol(context))),
          const SizedBox(height: 14),
          SizedBox(
            height: 118,
            width: double.infinity,
            child: points.isEmpty
                ? Center(child: Text('No check-in history yet', style: TextStyle(fontSize: 12, color: AppTheme.mutedCol(context))))
                : CustomPaint(painter: _AreaPainter(points: points)),
          ),
          if (points.isNotEmpty) ...[
            const SizedBox(height: 8),
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: points
                  .map((p) => Text(p.day, style: TextStyle(fontSize: 10.5, color: AppTheme.mutedCol(context))))
                  .toList(),
            ),
          ],
        ],
      ),
    );
  }
}

class _AreaPainter extends CustomPainter {
  final List<({String day, double val})> points;
  _AreaPainter({required this.points});

  @override
  void paint(Canvas canvas, Size size) {
    final maxV = math.max(1.0, points.fold<double>(0.0, (m, p) => math.max(m, p.val)));
    final gridPaint = Paint()
      ..color = Colors.white.withValues(alpha: 0.08)
      ..strokeWidth = 1;
    for (int i = 1; i <= 3; i++) {
      final y = size.height * (i / 4);
      canvas.drawLine(Offset(0, y), Offset(size.width, y), gridPaint);
    }

    final coords = <Offset>[];
    final step = points.length > 1 ? size.width / (points.length - 1) : size.width;
    for (int i = 0; i < points.length; i++) {
      final x = i * step;
      final norm = points[i].val / maxV;
      final y = size.height - 12 - norm * (size.height - 26);
      coords.add(Offset(x, y));
    }

    final linePath = Path()..moveTo(coords.first.dx, coords.first.dy);
    for (int i = 0; i < coords.length - 1; i++) {
      final p0 = coords[i];
      final p1 = coords[i + 1];
      final cx = (p0.dx + p1.dx) / 2;
      linePath.cubicTo(cx, p0.dy, cx, p1.dy, p1.dx, p1.dy);
    }

    final fillPath = Path.from(linePath)
      ..lineTo(coords.last.dx, size.height)
      ..lineTo(coords.first.dx, size.height)
      ..close();

    canvas.drawPath(
      fillPath,
      Paint()
        ..shader = LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [AppTheme.electricBlue.withValues(alpha: 0.42), AppTheme.skyBlue.withValues(alpha: 0.0)],
        ).createShader(Rect.fromLTWH(0, 0, size.width, size.height)),
    );

    canvas.drawPath(
      linePath,
      Paint()
        ..color = AppTheme.skyBlue
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.6,
    );

    for (final pt in coords) {
      canvas.drawCircle(pt, 4, Paint()..color = AppTheme.electricBlue);
      canvas.drawCircle(pt, 2.2, Paint()..color = Colors.white);
    }
  }

  @override
  bool shouldRepaint(covariant _AreaPainter old) => old.points != points;
}

/// Real INR Revenue Bar Chart (last 7 days) matching Reference Image 2
class RevenueBarChart extends StatelessWidget {
  final List<dynamic> series;
  const RevenueBarChart({super.key, required this.series});

  @override
  Widget build(BuildContext context) {
    final items = series.map((raw) {
      final m = raw as Map<String, dynamic>;
      return (day: (m['day'] ?? '').toString(), rev: ((m['revenue'] ?? 0) as num).toDouble());
    }).toList();
    final maxR = math.max(1.0, items.fold<double>(0.0, (m, i) => math.max(m, i.rev)));

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTheme.cardBg(context),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: AppTheme.borderCol(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text('Revenue Analytics (INR)', style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w800)),
              Icon(Icons.bar_chart_rounded, color: AppTheme.emeraldGreen, size: 19),
            ],
          ),
          const SizedBox(height: 4),
          Text('Verified paid parking settlements', style: TextStyle(fontSize: 11, color: AppTheme.mutedCol(context))),
          const SizedBox(height: 14),
          SizedBox(
            height: 110,
            child: items.isEmpty
                ? Center(child: Text('No verified payments yet', style: TextStyle(fontSize: 12, color: AppTheme.mutedCol(context))))
                : Row(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    mainAxisAlignment: MainAxisAlignment.spaceAround,
                    children: items.map((item) {
                      final h = item.rev <= 0 ? 4.0 : math.max(10.0, (item.rev / maxR) * 76.0);
                      return Column(
                        mainAxisAlignment: MainAxisAlignment.end,
                        children: [
                          if (item.rev > 0)
                            Text('₹${item.rev.toInt()}', style: const TextStyle(fontSize: 9, fontWeight: FontWeight.w700, color: AppTheme.skyBlue)),
                          const SizedBox(height: 3),
                          Container(
                            width: 18,
                            height: h,
                            decoration: BoxDecoration(
                              color: item.rev > 0 ? AppTheme.electricBlue : AppTheme.borderCol(context),
                              borderRadius: BorderRadius.circular(6),
                            ),
                          ),
                          const SizedBox(height: 6),
                          Text(item.day, style: TextStyle(fontSize: 10.5, color: AppTheme.mutedCol(context))),
                        ],
                      );
                    }).toList(),
                  ),
          ),
        ],
      ),
    );
  }
}

/// Visual Bay Occupancy Grid inspired by "Popular Used Spots" (real Supabase slot states)
class ParkingSpotsGridPreview extends StatelessWidget {
  final List<dynamic> slots;
  const ParkingSpotsGridPreview({super.key, required this.slots});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppTheme.cardBg(context),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: AppTheme.borderCol(context)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Expanded(child: Text('Live Parking Bays', style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w800))),
              _legendDot(AppTheme.electricBlue, 'Occupied'),
              const SizedBox(width: 10),
              _legendDot(AppTheme.emeraldGreen, 'Free'),
            ],
          ),
          const SizedBox(height: 12),
          if (slots.isEmpty)
            Text('No slots configured.', style: TextStyle(fontSize: 12, color: AppTheme.mutedCol(context)))
          else
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: slots.map((raw) {
                final s = raw as Map<String, dynamic>;
                final st = (s['status'] ?? 'available').toString();
                final occ = st == 'occupied';
                final maint = st == 'maintenance';
                final col = occ ? AppTheme.electricBlue : (maint ? AppTheme.amberWarning : AppTheme.emeraldGreen);
                return Container(
                  width: 68,
                  padding: const EdgeInsets.symmetric(vertical: 7, horizontal: 6),
                  decoration: BoxDecoration(
                    color: col.withValues(alpha: occ ? 0.28 : 0.12),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: col.withValues(alpha: 0.65)),
                  ),
                  child: Column(
                    children: [
                      Icon(occ ? Icons.directions_car_filled : Icons.local_parking_rounded, size: 15, color: col),
                      const SizedBox(height: 2),
                      Text(
                        (s['slot_number'] ?? '').toString(),
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w800),
                      ),
                    ],
                  ),
                );
              }).toList(),
            ),
        ],
      ),
    );
  }

  Widget _legendDot(Color c, String lbl) {
    return Row(
      children: [
        Container(width: 8, height: 8, decoration: BoxDecoration(color: c, shape: BoxShape.circle)),
        const SizedBox(width: 4),
        Text(lbl, style: const TextStyle(fontSize: 10.5)),
      ],
    );
  }
}
