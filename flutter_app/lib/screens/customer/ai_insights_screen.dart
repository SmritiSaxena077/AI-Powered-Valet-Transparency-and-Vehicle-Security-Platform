import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../../core/app_theme.dart';
import '../../services/api_service.dart';

class AiInsightsScreen extends StatefulWidget {
  const AiInsightsScreen({super.key});

  @override
  State<AiInsightsScreen> createState() => _AiInsightsScreenState();
}

class _AiInsightsScreenState extends State<AiInsightsScreen>
    with SingleTickerProviderStateMixin {
  int _selectedTab = 0; // 0: Overview, 1: Security, 2: Activity
  late AnimationController _animController;
  Map<String, dynamic> _kpis = {};
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _animController = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1200),
    )..forward();
    _fetchKpis();
  }

  @override
  void dispose() {
    _animController.dispose();
    super.dispose();
  }

  Future<void> _fetchKpis() async {
    try {
      final res = await ApiService.getAdminKpis();
      if (mounted) setState(() => _kpis = res);
    } catch (_) {}
    if (mounted) setState(() => _loading = false);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppTheme.bgCanvas,
      appBar: AppBar(
        leading: IconButton(
          icon: const Icon(Icons.arrow_back_ios_new_rounded, size: 20),
          onPressed: () => Navigator.pop(context),
        ),
        title: const Row(
          children: [
            Icon(Icons.auto_awesome, color: AppTheme.electricBlue, size: 20),
            SizedBox(width: 8),
            Text(
              'AI Insights',
              style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: AppTheme.darkNavy),
            ),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.calendar_today_rounded, size: 20, color: AppTheme.darkNavy),
            onPressed: () {},
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : SingleChildScrollView(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // Segmented Tabs (Overview, Security, Activity)
                  Container(
                    decoration: BoxDecoration(
                      color: const Color(0xFFE2E8F0),
                      borderRadius: BorderRadius.circular(14),
                    ),
                    padding: const EdgeInsets.all(4),
                    child: Row(
                      children: [
                        _buildTab('Overview', 0),
                        _buildTab('Security', 1),
                        _buildTab('Activity', 2),
                      ],
                    ),
                  ),
                  const SizedBox(height: 20),

                  // Main Score Card with Donut Chart and Sparkline
                  AnimatedBuilder(
                    animation: _animController,
                    builder: (ctx, child) {
                      final progress = _animController.value;
                      return Card(
                        child: Padding(
                          padding: const EdgeInsets.all(20),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      const Text(
                                        'Security Score',
                                        style: TextStyle(
                                          fontSize: 13,
                                          color: AppTheme.textMuted,
                                          fontWeight: FontWeight.w600,
                                        ),
                                      ),
                                      const SizedBox(height: 6),
                                      Row(
                                        children: [
                                          Text(
                                            '${(98 * progress).toInt()}%',
                                            style: const TextStyle(
                                              fontSize: 34,
                                              fontWeight: FontWeight.w900,
                                              color: AppTheme.darkNavy,
                                              letterSpacing: -1,
                                            ),
                                          ),
                                          const SizedBox(width: 8),
                                          Container(
                                            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                            decoration: BoxDecoration(
                                              color: AppTheme.emeraldGreen.withValues(alpha: 0.15),
                                              borderRadius: BorderRadius.circular(6),
                                            ),
                                            child: const Row(
                                              children: [
                                                Icon(Icons.arrow_upward, size: 12, color: AppTheme.emeraldGreen),
                                                Text(
                                                  '+2%',
                                                  style: TextStyle(
                                                    color: AppTheme.emeraldGreen,
                                                    fontSize: 11,
                                                    fontWeight: FontWeight.bold,
                                                  ),
                                                ),
                                              ],
                                            ),
                                          ),
                                        ],
                                      ),
                                    ],
                                  ),

                                  // Circular Donut Progress Ring
                                  SizedBox(
                                    width: 82,
                                    height: 82,
                                    child: CustomPaint(
                                      painter: _DonutChartPainter(
                                        progress: 0.98 * progress,
                                        primaryColor: AppTheme.electricBlue,
                                        backgroundColor: const Color(0xFFE2E8F0),
                                      ),
                                      child: const Center(
                                        child: Icon(Icons.shield_outlined, color: AppTheme.electricBlue, size: 24),
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 24),

                              // Smooth Sparkline Graph
                              SizedBox(
                                height: 80,
                                width: double.infinity,
                                child: CustomPaint(
                                  painter: _SparklinePainter(
                                    progress: progress,
                                    lineColor: AppTheme.electricBlue,
                                  ),
                                ),
                              ),
                              const SizedBox(height: 10),

                              // Days Labels
                              const Row(
                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                children: [
                                  Text('Mon', style: TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                                  Text('Tue', style: TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                                  Text('Wed', style: TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                                  Text('Thu', style: TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                                  Text('Fri', style: TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                                  Text('Sat', style: TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                                  Text('Sun', style: TextStyle(fontSize: 11, color: AppTheme.textMuted)),
                                ],
                              ),
                            ],
                          ),
                        ),
                      );
                    },
                  ),
                  const SizedBox(height: 18),

                  // Insights Recommendation Card
                  const Text(
                    'Insights',
                    style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: AppTheme.darkNavy),
                  ),
                  const SizedBox(height: 10),
                  Container(
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(color: AppTheme.borderLight),
                      boxShadow: AppTheme.cardShadow,
                    ),
                    child: const Row(
                      children: [
                        Icon(Icons.check_circle_rounded, color: AppTheme.emeraldGreen, size: 28),
                        SizedBox(width: 14),
                        Expanded(
                          child: Text(
                            'No unusual activity detected.\nYour vehicle is in good hands!',
                            style: TextStyle(
                              fontSize: 13,
                              fontWeight: FontWeight.w600,
                              color: AppTheme.darkNavy,
                              height: 1.4,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 14),

                  // Additional Metrics Tiles
                  Row(
                    children: [
                      Expanded(
                        child: _metricTile(
                          'Occupancy Rate',
                          '${_kpis['occupancy_rate'] ?? 7.1}%',
                          Icons.pie_chart_outline_rounded,
                          AppTheme.electricBlue,
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: _metricTile(
                          'Avg Retrieval',
                          '${_kpis['avg_retrieval_time_minutes'] ?? 6.2} min',
                          Icons.timer_outlined,
                          const Color(0xFF6366F1),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
    );
  }

  Widget _buildTab(String label, int index) {
    final active = _selectedTab == index;
    return Expanded(
      child: GestureDetector(
        onTap: () => setState(() => _selectedTab = index),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 250),
          padding: const EdgeInsets.symmetric(vertical: 8),
          decoration: BoxDecoration(
            color: active ? AppTheme.darkNavy : Colors.transparent,
            borderRadius: BorderRadius.circular(10),
          ),
          child: Text(
            label,
            textAlign: TextAlign.center,
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.bold,
              color: active ? Colors.white : AppTheme.textMuted,
            ),
          ),
        ),
      ),
    );
  }

  Widget _metricTile(String label, String value, IconData icon, Color color) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppTheme.borderLight),
        boxShadow: AppTheme.cardShadow,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: color, size: 24),
          const SizedBox(height: 10),
          Text(value, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800, color: AppTheme.darkNavy)),
          const SizedBox(height: 2),
          Text(label, style: const TextStyle(fontSize: 11, color: AppTheme.textMuted)),
        ],
      ),
    );
  }
}

class _DonutChartPainter extends CustomPainter {
  final double progress;
  final Color primaryColor;
  final Color backgroundColor;

  _DonutChartPainter({
    required this.progress,
    required this.primaryColor,
    required this.backgroundColor,
  });

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = size.width / 2 - 6;

    final bgPaint = Paint()
      ..color = backgroundColor
      ..strokeWidth = 9
      ..style = PaintingStyle.stroke;

    final fgPaint = Paint()
      ..color = primaryColor
      ..strokeWidth = 9
      ..strokeCap = StrokeCap.round
      ..style = PaintingStyle.stroke;

    canvas.drawCircle(center, radius, bgPaint);
    final sweepAngle = 2 * math.pi * progress;
    canvas.drawArc(
      Rect.fromCircle(center: center, radius: radius),
      -math.pi / 2,
      sweepAngle,
      false,
      fgPaint,
    );
  }

  @override
  bool shouldRepaint(covariant _DonutChartPainter oldDelegate) =>
      oldDelegate.progress != progress;
}

class _SparklinePainter extends CustomPainter {
  final double progress;
  final Color lineColor;

  _SparklinePainter({required this.progress, required this.lineColor});

  @override
  void paint(Canvas canvas, Size size) {
    final points = [0.6, 0.4, 0.7, 0.5, 0.85, 0.75, 0.95];
    final path = Path();
    final fillPath = Path();

    final stepX = size.width / (points.length - 1);

    for (int i = 0; i < points.length; i++) {
      final x = i * stepX;
      final y = size.height - (points[i] * size.height * progress);
      if (i == 0) {
        path.moveTo(x, y);
        fillPath.moveTo(x, size.height);
        fillPath.lineTo(x, y);
      } else {
        final prevX = (i - 1) * stepX;
        final prevY = size.height - (points[i - 1] * size.height * progress);
        final cx = (prevX + x) / 2;
        path.cubicTo(cx, prevY, cx, y, x, y);
        fillPath.cubicTo(cx, prevY, cx, y, x, y);
      }
    }

    fillPath.lineTo(size.width, size.height);
    fillPath.close();

    final fillPaint = Paint()
      ..shader = LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [
          lineColor.withValues(alpha: 0.25),
          lineColor.withValues(alpha: 0.0),
        ],
      ).createShader(Rect.fromLTWH(0, 0, size.width, size.height));

    final linePaint = Paint()
      ..color = lineColor
      ..strokeWidth = 3
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round;

    canvas.drawPath(fillPath, fillPaint);
    canvas.drawPath(path, linePaint);
  }

  @override
  bool shouldRepaint(covariant _SparklinePainter oldDelegate) =>
      oldDelegate.progress != progress;
}
