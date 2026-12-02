import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../core/api_config.dart';
import '../../core/app_theme.dart';
import '../../services/api_service.dart';
import '../tracking/live_map_screen.dart';

String _serverOrigin() {
  final base = ApiConfig.baseUrl;
  if (base.endsWith('/api')) {
    return base.substring(0, base.length - 4);
  }
  return base;
}

Future<void> _launchExternalUri(BuildContext context, String rawUrl) async {
  final uri = Uri.tryParse(rawUrl);
  if (uri == null) return;
  try {
    final launched = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!launched && context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not open: $rawUrl')),
      );
    }
  } catch (e) {
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Unable to launch link: $e')),
      );
    }
  }
}

Future<bool> showHandoverVerificationDialog(
  BuildContext context, {
  int? requestId,
  required int ticketId,
  required String plate,
  required String customerName,
  String? slotNumber,
}) async {
  String method = 'pin';
  final codeCtrl = TextEditingController();
  final notesCtrl = TextEditingController();
  bool submitting = false;
  String? errorMsg;

  final result = await showDialog<bool>(
    context: context,
    barrierDismissible: false,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setModalState) => AlertDialog(
        backgroundColor: AppTheme.surfaceCard,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
          side: const BorderSide(color: AppTheme.borderNavy),
        ),
        title: Row(
          children: [
            const Icon(Icons.verified_user_rounded, color: AppTheme.emeraldGreen),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                'Verify & Hand Over • $plate',
                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
              ),
            ),
          ],
        ),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Customer: $customerName${slotNumber != null ? '\nSlot $slotNumber will be released automatically.' : ''}',
                style: const TextStyle(fontSize: 12.5, color: AppTheme.textSecondary),
              ),
              const SizedBox(height: 14),
              DropdownButtonFormField<String>(
                initialValue: method,
                decoration: const InputDecoration(labelText: 'Verification Method'),
                dropdownColor: AppTheme.surfaceElevated,
                items: const [
                  DropdownMenuItem(value: 'pin', child: Text('4-Digit Ticket PIN')),
                  DropdownMenuItem(value: 'phone_last4', child: Text('Customer Phone Last 4 Digits')),
                  DropdownMenuItem(value: 'qr', child: Text('Ticket ID / QR Code')),
                ],
                onChanged: (v) => setModalState(() => method = v ?? 'pin'),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: codeCtrl,
                decoration: InputDecoration(
                  labelText: method == 'pin'
                      ? 'Enter 4-Digit Ticket PIN'
                      : method == 'phone_last4'
                          ? 'Last 4 Digits of Mobile'
                          : 'Ticket ID (e.g. TKT-...)',
                  prefixIcon: const Icon(Icons.pin_outlined, size: 20),
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: notesCtrl,
                decoration: const InputDecoration(
                  labelText: 'Handover Notes (Optional)',
                  prefixIcon: Icon(Icons.notes_outlined, size: 20),
                ),
              ),
              if (errorMsg != null) ...[
                const SizedBox(height: 10),
                Text(errorMsg!, style: const TextStyle(color: AppTheme.alertCoral, fontSize: 12)),
              ],
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: submitting ? null : () => Navigator.pop(ctx, false),
            child: const Text('Cancel', style: TextStyle(color: AppTheme.textMuted)),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppTheme.emeraldGreen),
            onPressed: submitting
                ? null
                : () async {
                    if (codeCtrl.text.trim().isEmpty) {
                      setModalState(() => errorMsg = 'Please enter verification code.');
                      return;
                    }
                    setModalState(() {
                      submitting = true;
                      errorMsg = null;
                    });
                    try {
                      if (requestId != null) {
                        await ApiService.completeHandover(
                          requestId: requestId,
                          method: method,
                          code: codeCtrl.text.trim(),
                          notes: notesCtrl.text.trim(),
                        );
                      } else {
                        await ApiService.completeDirectHandover(
                          ticketId: ticketId,
                          method: method,
                          code: codeCtrl.text.trim(),
                          notes: notesCtrl.text.trim(),
                        );
                      }
                      if (ctx.mounted) Navigator.pop(ctx, true);
                    } catch (e) {
                      setModalState(() {
                        submitting = false;
                        errorMsg = e.toString();
                      });
                    }
                  },
            child: submitting
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                  )
                : const Text('Confirm Handover'),
          ),
        ],
      ),
    ),
  );
  codeCtrl.dispose();
  notesCtrl.dispose();
  return result == true;
}

Future<void> showTicketDetailSheet(
  BuildContext context,
  Map<String, dynamic> ticket, {
  VoidCallback? onUpdated,
}) async {
  final ticketId = ticket['id'] as int;
  final ticketUuid = (ticket['ticket_uuid'] ?? '').toString();
  final pin = (ticket['pin_code'] ?? '----').toString();
  final status = (ticket['status'] ?? 'parked').toString();
  final vehicle = (ticket['vehicle'] as Map<String, dynamic>?) ?? {};
  final slot = (ticket['parking_slot'] as Map<String, dynamic>?) ?? {};
  final images = (ticket['images'] as List<dynamic>?) ?? [];
  final plate = (vehicle['license_plate'] ?? 'Vehicle').toString();
  final brandModel = '${vehicle['make'] ?? ''} ${vehicle['model'] ?? ''}'.trim();
  final color = (vehicle['color'] ?? '').toString();
  final custName = (ticket['customer_name'] ?? 'Walk-in Customer').toString();
  final custPhone = (ticket['customer_phone'] ?? '').toString();
  final publicUrl = '${_serverOrigin()}/ticket/$ticketUuid';

  await showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: AppTheme.surfaceCard,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
    ),
    builder: (ctx) {
      bool sending = false;
      String? deliveryBanner;
      String? launchSmsUri;
      String? launchWaUrl;

      return StatefulBuilder(
        builder: (ctx, setSheetState) {
          Future<void> sendVia(String channel) async {
            setSheetState(() {
              sending = true;
              deliveryBanner = null;
            });
            try {
              final res = await ApiService.sendTicketLink(
                ticketId: ticketId,
                channel: channel,
                phone: custPhone.isNotEmpty ? custPhone : null,
              );
              setSheetState(() {
                sending = false;
                deliveryBanner = (res['provider_notice'] ?? 'Ticket prepared.').toString();
                launchSmsUri = res['sms_uri']?.toString();
                launchWaUrl = res['wa_me_url']?.toString();
              });
              onUpdated?.call();
            } catch (e) {
              setSheetState(() {
                sending = false;
                deliveryBanner = 'Error: $e';
              });
            }
          }

          return DraggableScrollableSheet(
            expand: false,
            initialChildSize: 0.86,
            maxChildSize: 0.95,
            minChildSize: 0.5,
            builder: (_, scrollCtrl) => ListView(
              controller: scrollCtrl,
              padding: const EdgeInsets.fromLTRB(20, 14, 20, 28),
              children: [
                Center(
                  child: Container(
                    width: 42,
                    height: 4,
                    decoration: BoxDecoration(
                      color: AppTheme.borderNavy,
                      borderRadius: BorderRadius.circular(4),
                    ),
                  ),
                ),
                const SizedBox(height: 14),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          plate,
                          style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w900),
                        ),
                        Text(
                          '$brandModel • $color',
                          style: const TextStyle(fontSize: 13, color: AppTheme.textMuted),
                        ),
                      ],
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                      decoration: BoxDecoration(
                        color: AppTheme.statusColor(status).withValues(alpha: 0.16),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(
                          color: AppTheme.statusColor(status).withValues(alpha: 0.45),
                        ),
                      ),
                      child: Text(
                        AppTheme.statusLabel(status),
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w800,
                          color: AppTheme.statusColor(status),
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 16),

                // QR + PIN + Slot Card
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: AppTheme.darkNavy,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: AppTheme.borderNavy),
                  ),
                  child: Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(6),
                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: QrImageView(
                          data: publicUrl,
                          version: QrVersions.auto,
                          size: 86,
                        ),
                      ),
                      const SizedBox(width: 14),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              ticketUuid,
                              style: const TextStyle(
                                fontWeight: FontWeight.w800,
                                color: AppTheme.skyBlue,
                                fontSize: 13,
                              ),
                            ),
                            const SizedBox(height: 4),
                            Text('Customer: $custName', style: const TextStyle(fontSize: 12.5)),
                            Text('Mobile: $custPhone', style: const TextStyle(fontSize: 12, color: AppTheme.textMuted)),
                            const SizedBox(height: 6),
                            Text(
                              'Zone ${slot['section'] ?? '-'} • ${slot['floor_level'] ?? '-'} • Slot ${slot['slot_number'] ?? '-'}',
                              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                            ),
                            Text(
                              'Handover PIN: $pin',
                              style: const TextStyle(
                                fontSize: 14,
                                fontWeight: FontWeight.w900,
                                color: AppTheme.emeraldGreen,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 14),

                // Send Customer Ticket via SMS / WhatsApp
                const Text(
                  'Send Digital Ticket to Customer',
                  style: TextStyle(fontSize: 14, fontWeight: FontWeight.w800),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: ElevatedButton.icon(
                        onPressed: sending ? null : () => sendVia('sms'),
                        icon: const Icon(Icons.sms_outlined, size: 18),
                        label: const Text('Send SMS'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: ElevatedButton.icon(
                        style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF16A34A)),
                        onPressed: sending ? null : () => sendVia('whatsapp'),
                        icon: const Icon(Icons.chat_bubble_outline_rounded, size: 18),
                        label: const Text('WhatsApp'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () => _launchExternalUri(ctx, publicUrl),
                        icon: const Icon(Icons.open_in_browser_rounded, size: 17),
                        label: const Text('Open Web Ticket'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () {
                          Clipboard.setData(ClipboardData(text: publicUrl));
                          ScaffoldMessenger.of(ctx).showSnackBar(
                            const SnackBar(content: Text('Ticket link copied to clipboard')),
                          );
                        },
                        icon: const Icon(Icons.copy_rounded, size: 17),
                        label: const Text('Copy Link'),
                      ),
                    ),
                  ],
                ),

                if (deliveryBanner != null) ...[
                  const SizedBox(height: 10),
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: AppTheme.softBlueTint.withValues(alpha: 0.45),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: AppTheme.skyBlue.withValues(alpha: 0.35)),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(deliveryBanner!, style: const TextStyle(fontSize: 12)),
                        if (launchSmsUri != null || launchWaUrl != null) ...[
                          const SizedBox(height: 8),
                          Wrap(
                            spacing: 8,
                            children: [
                              if (launchSmsUri != null)
                                ActionChip(
                                  label: const Text('Open Phone SMS App'),
                                  onPressed: () => _launchExternalUri(ctx, launchSmsUri!),
                                ),
                              if (launchWaUrl != null)
                                ActionChip(
                                  label: const Text('Open WhatsApp App'),
                                  onPressed: () => _launchExternalUri(ctx, launchWaUrl!),
                                ),
                            ],
                          ),
                        ],
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 16),

                // Inspection Photos
                Text(
                  'Vehicle Camera Photos (${images.length})',
                  style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w800),
                ),
                const SizedBox(height: 8),
                if (images.isEmpty)
                  const Text(
                    'No photos attached yet.',
                    style: TextStyle(fontSize: 12.5, color: AppTheme.textMuted),
                  )
                else
                  SizedBox(
                    height: 112,
                    child: ListView.separated(
                      scrollDirection: Axis.horizontal,
                      itemCount: images.length,
                      separatorBuilder: (_, __) => const SizedBox(width: 10),
                      itemBuilder: (_, idx) {
                        final img = images[idx] as Map<String, dynamic>;
                        final rawPath = (img['file_path'] ?? '').toString();
                        final fullUrl = rawPath.startsWith('http') ? rawPath : '${_serverOrigin()}$rawPath';
                        return Container(
                          width: 140,
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: AppTheme.borderNavy),
                            color: AppTheme.darkNavy,
                          ),
                          clipBehavior: Clip.antiAlias,
                          child: Stack(
                            fit: StackFit.expand,
                            children: [
                              Image.network(
                                fullUrl,
                                fit: BoxFit.cover,
                                errorBuilder: (_, __, ___) => const Center(
                                  child: Icon(Icons.image_not_supported, color: AppTheme.textMuted),
                                ),
                              ),
                              Positioned(
                                bottom: 6,
                                left: 6,
                                child: Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                  decoration: BoxDecoration(
                                    color: AppTheme.bgCanvas.withValues(alpha: 0.85),
                                    borderRadius: BorderRadius.circular(6),
                                  ),
                                  child: Text(
                                    (img['angle'] ?? 'photo').toString().toUpperCase(),
                                    style: const TextStyle(
                                      fontSize: 10,
                                      fontWeight: FontWeight.w800,
                                      color: AppTheme.skyBlue,
                                    ),
                                  ),
                                ),
                              ),
                            ],
                          ),
                        );
                      },
                    ),
                  ),
                const SizedBox(height: 18),

                // Operations Actions
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        icon: const Icon(Icons.map_outlined, size: 18),
                        label: const Text('Live GPS Map'),
                        onPressed: () {
                          Navigator.pop(ctx);
                          Navigator.push(
                            context,
                            MaterialPageRoute(
                              builder: (_) => LiveMapScreen(
                                ticketId: ticketId,
                                ticketUuid: ticketUuid,
                                vehiclePlate: plate,
                              ),
                            ),
                          );
                        },
                      ),
                    ),
                    if (status != 'completed') ...[
                      const SizedBox(width: 10),
                      Expanded(
                        child: ElevatedButton.icon(
                          style: ElevatedButton.styleFrom(backgroundColor: AppTheme.emeraldGreen),
                          icon: const Icon(Icons.verified_rounded, size: 18),
                          label: const Text('Hand Over'),
                          onPressed: () async {
                            final ok = await showHandoverVerificationDialog(
                              ctx,
                              ticketId: ticketId,
                              plate: plate,
                              customerName: custName,
                              slotNumber: slot['slot_number']?.toString(),
                            );
                            if (ok && ctx.mounted) {
                              Navigator.pop(ctx);
                              onUpdated?.call();
                            }
                          },
                        ),
                      ),
                    ],
                  ],
                ),
              ],
            ),
          );
        },
      );
    },
  );
}
