import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';
import 'package:provider/provider.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../core/api_config.dart';
import '../../core/app_theme.dart';
import '../../providers/auth_provider.dart';
import '../../services/api_service.dart';
import '../../widgets/vehicle_3d_viewer.dart';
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
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Could not open: $rawUrl')));
    }
  } catch (e) {
    if (context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Unable to launch link: $e')));
    }
  }
}

Future<ImageSource?> pickPhotoSourceSheet(
  BuildContext context, {
  String title = 'Choose Photo Source',
}) async {
  return showModalBottomSheet<ImageSource>(
    context: context,
    backgroundColor: AppTheme.cardBg(context),
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
    ),
    builder: (ctx) => SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: const TextStyle(fontSize: 15.5, fontWeight: FontWeight.w800)),
            const SizedBox(height: 8),
            ListTile(
              leading: const CircleAvatar(
                backgroundColor: AppTheme.softBlueTint,
                child: Icon(Icons.photo_camera_rounded, color: AppTheme.skyBlue),
              ),
              title: const Text('Take Photo (Camera)', style: TextStyle(fontWeight: FontWeight.w700)),
              subtitle: const Text('Capture live photo of vehicle', style: TextStyle(fontSize: 12)),
              onTap: () => Navigator.pop(ctx, ImageSource.camera),
            ),
            ListTile(
              leading: const CircleAvatar(
                backgroundColor: AppTheme.softBlueTint,
                child: Icon(Icons.photo_library_outlined, color: AppTheme.emeraldGreen),
              ),
              title: const Text('Upload from Gallery', style: TextStyle(fontWeight: FontWeight.w700)),
              subtitle: const Text('Pick saved vehicle image from device', style: TextStyle(fontSize: 12)),
              onTap: () => Navigator.pop(ctx, ImageSource.gallery),
            ),
          ],
        ),
      ),
    ),
  );
}

Future<bool> showHandoverVerificationDialog(
  BuildContext context, {
  required int ticketId,
  required String plate,
  required String customerName,
  String? ticketUuid,
  String? slotNumber,
}) async {
  final otpCtrl = TextEditingController();
  final notesCtrl = TextEditingController();
  final fallbackReasonCtrl = TextEditingController();
  final isAdmin = context.read<AuthProvider>().isAdmin;
  final displayTicketId = (ticketUuid != null && ticketUuid.trim().isNotEmpty)
      ? ticketUuid.trim()
      : 'TKT-$ticketId';

  bool otpVerified = false;
  bool verifyingOtp = false;
  bool completingHandover = false;
  bool showFallback = false;
  String? errorMsg;

  final result = await showDialog<bool>(
    context: context,
    barrierDismissible: false,
    builder: (ctx) => StatefulBuilder(
      builder: (ctx, setModalState) => AlertDialog(
        backgroundColor: AppTheme.cardBg(ctx),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
          side: BorderSide(color: AppTheme.borderCol(ctx)),
        ),
        title: Row(
          children: [
            Icon(
              otpVerified ? Icons.verified_rounded : Icons.verified_user_rounded,
              color: AppTheme.emeraldGreen,
            ),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                'Verify Customer OTP',
                style: const TextStyle(fontSize: 16.5, fontWeight: FontWeight.w800),
              ),
            ),
          ],
        ),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: AppTheme.elevatedBg(ctx).withValues(alpha: 0.45),
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppTheme.borderCol(ctx)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Vehicle Number: $plate', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14)),
                    const SizedBox(height: 2),
                    Text('Customer Ticket ID: $displayTicketId', style: TextStyle(fontSize: 12, color: AppTheme.skyBlue, fontWeight: FontWeight.w700)),
                    const SizedBox(height: 2),
                    Text(
                      'Customer: $customerName${slotNumber != null ? ' • Slot $slotNumber' : ''}',
                      style: TextStyle(fontSize: 12, color: AppTheme.secondaryText(ctx)),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: otpCtrl,
                enabled: !otpVerified && !verifyingOtp && !completingHandover,
                keyboardType: TextInputType.number,
                maxLength: 6,
                style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800, letterSpacing: 4),
                decoration: const InputDecoration(
                  labelText: 'Enter 6-Digit OTP *',
                  hintText: '6-digit customer OTP',
                  counterText: '',
                  prefixIcon: Icon(Icons.pin_outlined),
                ),
              ),
              const SizedBox(height: 10),
              if (!otpVerified)
                SizedBox(
                  width: double.infinity,
                  child: ElevatedButton.icon(
                    onPressed: verifyingOtp
                        ? null
                        : () async {
                            final code = otpCtrl.text.trim();
                            if (code.length != 6) {
                              setModalState(() => errorMsg = 'Please enter the exact 6-digit OTP from the customer ticket.');
                              return;
                            }
                            setModalState(() {
                              verifyingOtp = true;
                              errorMsg = null;
                            });
                            try {
                              final res = await ApiService.verifyPickupOtp(
                                ticketId: ticketId,
                                otpCode: code,
                              );
                              setModalState(() {
                                verifyingOtp = false;
                                otpVerified = res['verified'] == true;
                              });
                            } catch (e) {
                              setModalState(() {
                                verifyingOtp = false;
                                errorMsg = e.toString();
                              });
                            }
                          },
                    icon: verifyingOtp
                        ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                        : const Icon(Icons.check_circle_outline_rounded, size: 18),
                    label: Text(verifyingOtp ? 'Verifying OTP...' : 'Verify OTP'),
                  ),
                ),
              if (otpVerified) ...[
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: AppTheme.emeraldGreen.withValues(alpha: 0.16),
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: AppTheme.emeraldGreen),
                  ),
                  child: const Row(
                    children: [
                      Icon(Icons.verified_rounded, color: AppTheme.emeraldGreen, size: 20),
                      SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          'OTP VERIFIED SUCCESSFULLY\nYou may now confirm the final vehicle handover.',
                          style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w800, color: AppTheme.emeraldGreen),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 10),
              ],
              const SizedBox(height: 10),
              TextField(
                controller: notesCtrl,
                enabled: !completingHandover,
                decoration: const InputDecoration(labelText: 'Handover Notes (Optional)'),
              ),
              if (!otpVerified)
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Text(
                    'Ask the customer for the 6-digit OTP shown on their QR Digital Ticket (or SMS).',
                    style: TextStyle(fontSize: 11.5, color: AppTheme.mutedCol(ctx)),
                  ),
                ),
              if (isAdmin && !otpVerified) ...[
                TextButton(
                  onPressed: () => setModalState(() => showFallback = !showFallback),
                  child: Text(showFallback ? 'Hide Management Fallback' : 'Management Audited Fallback Override', style: const TextStyle(fontSize: 11.5)),
                ),
                if (showFallback) ...[
                  TextField(
                    controller: fallbackReasonCtrl,
                    decoration: const InputDecoration(
                      labelText: 'Audited Override Reason *',
                      hintText: 'e.g. Verified physical ID after OTP issue',
                    ),
                  ),
                  const SizedBox(height: 8),
                  ElevatedButton(
                    style: ElevatedButton.styleFrom(backgroundColor: AppTheme.amberWarning),
                    onPressed: completingHandover
                        ? null
                        : () async {
                            if (fallbackReasonCtrl.text.trim().length < 5) {
                              setModalState(() => errorMsg = 'Enter a detailed reason (min 5 chars).');
                              return;
                            }
                            setModalState(() {
                              completingHandover = true;
                              errorMsg = null;
                            });
                            try {
                              await ApiService.managementFallbackHandover(
                                ticketId: ticketId,
                                reason: fallbackReasonCtrl.text.trim(),
                                notes: notesCtrl.text.trim(),
                              );
                              if (ctx.mounted) Navigator.pop(ctx, true);
                            } catch (e) {
                              setModalState(() {
                                completingHandover = false;
                                errorMsg = e.toString();
                              });
                            }
                          },
                    child: const Text('Approve Audited Fallback Handover'),
                  ),
                ],
              ],
              if (errorMsg != null) ...[
                const SizedBox(height: 10),
                Container(
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: AppTheme.alertCoral.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: AppTheme.alertCoral.withValues(alpha: 0.4)),
                  ),
                  child: Text(errorMsg!, style: const TextStyle(fontSize: 12, color: AppTheme.alertCoral, fontWeight: FontWeight.w600)),
                ),
              ],
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: (verifyingOtp || completingHandover) ? null : () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(
              backgroundColor: otpVerified ? AppTheme.emeraldGreen : Colors.grey.shade700,
            ),
            onPressed: (!otpVerified || completingHandover)
                ? null
                : () async {
                    setModalState(() {
                      completingHandover = true;
                      errorMsg = null;
                    });
                    try {
                      await ApiService.confirmFinalHandover(
                        ticketId: ticketId,
                        notes: notesCtrl.text.trim(),
                      );
                      if (ctx.mounted) Navigator.pop(ctx, true);
                    } catch (e) {
                      setModalState(() {
                        completingHandover = false;
                        errorMsg = e.toString();
                      });
                    }
                  },
            child: completingHandover
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                : const Text('Confirm Final Handover'),
          ),
        ],
      ),
    ),
  );
  otpCtrl.dispose();
  notesCtrl.dispose();
  fallbackReasonCtrl.dispose();
  return result == true;
}

Future<void> showTicketDetailSheet(
  BuildContext context,
  Map<String, dynamic> ticket, {
  VoidCallback? onUpdated,
}) async {
  final ticketId = ticket['id'] as int;
  final ticketUuid = (ticket['ticket_uuid'] ?? '').toString();
  final token = (ticket['public_access_token'] ?? ticketUuid).toString();
  final status = (ticket['status'] ?? 'parked').toString();
  final vehicle = (ticket['vehicle'] as Map<String, dynamic>?) ?? {};
  final slot = (ticket['parking_slot'] as Map<String, dynamic>?) ?? {};
  final plate = (vehicle['license_plate'] ?? 'Vehicle').toString();
  final brand = (vehicle['make'] ?? '').toString();
  final model = (vehicle['model'] ?? '').toString();
  final brandModel = '$brand $model'.trim();
  final color = (vehicle['color'] ?? 'Blue').toString();
  final vType = (vehicle['vehicle_type'] ?? 'Sedan').toString();
  final custName = (ticket['customer_name'] ?? 'Walk-in Customer').toString();
  final custPhone = (ticket['customer_phone'] ?? '').toString();
  final publicUrl = '${_serverOrigin()}/ticket/$token';
  final receiptUrl = '${_serverOrigin()}/receipt/$token';

  await showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    backgroundColor: AppTheme.cardBg(context),
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(24))),
    builder: (ctx) {
      bool sending = false;
      bool capturingAfter = false;
      bool comparing = false;
      bool confirmingReport = false;
      bool showComparison = false;
      String? deliveryBanner;
      String? launchSmsUri;
      String? launchWaUrl;
      Map<String, dynamic>? inspectionData;
      Map<String, dynamic>? comparisonReport;
      Map<String, dynamic>? paymentData;
      bool initialized = false;

      Future<void> loadExtras(StateSetter setSheetState) async {
        try {
          final res = await Future.wait([
            ApiService.getInspectionReport(ticketId),
            ApiService.getTicketPayment(ticketId),
          ]);
          if (ctx.mounted) {
            final insp = res[0];
            setSheetState(() {
              inspectionData = insp;
              comparisonReport = insp['latest_comparison_report'] as Map<String, dynamic>?;
              paymentData = res[1];
            });
          }
        } catch (_) {}
      }

      Future<void> runAutoComparison(StateSetter setSheetState) async {
        setSheetState(() => comparing = true);
        try {
          final rep = await ApiService.runFullDamageComparison(ticketId);
          await loadExtras(setSheetState);
          if (ctx.mounted) {
            setSheetState(() {
              comparisonReport = rep;
            });
          }
          onUpdated?.call();
        } catch (e) {
          if (ctx.mounted) {
            ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text(e.toString())));
          }
        } finally {
          if (ctx.mounted) setSheetState(() => comparing = false);
        }
      }

      return StatefulBuilder(
        builder: (ctx, setSheetState) {
          if (!initialized) {
            initialized = true;
            loadExtras(setSheetState);
          }

          final beforePhotos = (inspectionData?['before_parking_photos'] as List<dynamic>?) ??
              ((ticket['images'] as List<dynamic>?) ?? [])
                  .where((i) => i['phase'] != 'after_handover' && i['phase'] != 'check_out')
                  .toList();
          final afterPhotos = (inspectionData?['after_handover_photos'] as List<dynamic>?) ??
              ((ticket['images'] as List<dynamic>?) ?? [])
                  .where((i) => i['phase'] == 'after_handover' || i['phase'] == 'check_out')
                  .toList();
          final pairs = (inspectionData?['side_by_side_comparison'] as List<dynamic>?) ?? [];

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

          Future<bool> captureInspectionPhoto({
            required String angle,
            bool isEntry = false,
          }) async {
            final src = await pickPhotoSourceSheet(
              ctx,
              title: isEntry ? 'Capture BEFORE Photo ($angle)' : 'Capture AFTER Photo ($angle)',
            );
            if (src == null) return false;
            final picker = ImagePicker();
            final XFile? pic = await picker.pickImage(source: src, imageQuality: 85, maxWidth: 1600);
            if (pic == null) return false;
            setSheetState(() => capturingAfter = true);
            try {
              final upRes = await ApiService.uploadInspectionPhoto(
                ticketId: ticketId,
                filePath: pic.path,
                angle: angle,
                phase: isEntry ? 'before_parking' : 'after_handover',
                inspectionType: isEntry ? 'ENTRY' : 'EXIT',
              );
              await loadExtras(setSheetState);
              final loadedBefore = (inspectionData?['before_parking_photos'] as List<dynamic>?) ?? beforePhotos;
              final loadedAfter = (inspectionData?['after_handover_photos'] as List<dynamic>?) ?? afterPhotos;
              if (!isEntry && loadedBefore.isNotEmpty && loadedAfter.isNotEmpty) {
                await runAutoComparison(setSheetState);
              }
              onUpdated?.call();
              if (ctx.mounted && upRes['quality_warning'] != null) {
                ScaffoldMessenger.of(ctx).showSnackBar(
                  SnackBar(
                    content: Text('Quality check ($angle): ${upRes['quality_warning']}'),
                    backgroundColor: AppTheme.amberWarning,
                  ),
                );
              }
              return true;
            } catch (e) {
              if (ctx.mounted) {
                ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text('Photo upload error: $e')));
              }
              return false;
            } finally {
              if (ctx.mounted) setSheetState(() => capturingAfter = false);
            }
          }

          Future<void> promptCaptureThenCompare({required bool needEntry}) async {
            const allAngles = [
              {'key': 'front', 'label': 'Front'},
              {'key': 'rear', 'label': 'Rear'},
              {'key': 'left', 'label': 'Left'},
              {'key': 'right', 'label': 'Right'},
              {'key': 'bonnet_windshield', 'label': 'Bonnet & Glass'},
              {'key': 'wheels_tyres', 'label': 'Wheels & Tyres'},
              {'key': 'damage', 'label': 'Close-Up'},
            ];
            final entryAngles = beforePhotos.map((p) => (p['angle'] ?? '').toString()).toSet();
            final orderedAngles = needEntry
                ? allAngles
                : [
                    ...allAngles.where((a) => entryAngles.contains(a['key'])),
                    ...allAngles.where((a) => !entryAngles.contains(a['key'])),
                  ];

            final selectedAngle = await showModalBottomSheet<String>(
              context: ctx,
              backgroundColor: AppTheme.cardBg(ctx),
              shape: const RoundedRectangleBorder(
                borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
              ),
              builder: (mCtx) => SafeArea(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(18, 16, 18, 20),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        needEntry ? 'Step 1: Capture BEFORE Photo' : 'Step 2: Capture AFTER Photo to Compare',
                        style: const TextStyle(fontSize: 15.5, fontWeight: FontWeight.w800),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        needEntry
                            ? 'Select an angle to capture the vehicle condition before parking:'
                            : 'Select a matching angle (marked ★) to capture the AFTER photo and auto-generate the AI Comparison Report:',
                        style: TextStyle(fontSize: 12, color: AppTheme.mutedCol(mCtx)),
                      ),
                      const SizedBox(height: 12),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          for (final a in orderedAngles)
                            ActionChip(
                              avatar: Icon(
                                entryAngles.contains(a['key']) && !needEntry ? Icons.star_rounded : Icons.add_a_photo_outlined,
                                size: 16,
                                color: AppTheme.skyBlue,
                              ),
                              label: Text(
                                (!needEntry && entryAngles.contains(a['key'])) ? '${a['label']} ★' : a['label']!,
                                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                              ),
                              onPressed: () => Navigator.pop(mCtx, a['key']!),
                            ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
            );
            if (selectedAngle != null) {
              await captureInspectionPhoto(angle: selectedAngle, isEntry: needEntry);
            }
          }

          Future<void> openDeskPaymentDialog() async {
            String method = 'upi_terminal';
            final refCtrl = TextEditingController();
            String? payErr;
            final ok = await showDialog<bool>(
              context: ctx,
              builder: (dCtx) => StatefulBuilder(
                builder: (dCtx, setPayState) => AlertDialog(
                  backgroundColor: AppTheme.cardBg(dCtx),
                  title: const Text('Record Verified Settlement'),
                  content: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      DropdownButtonFormField<String>(
                        initialValue: method,
                        items: const [
                          DropdownMenuItem(value: 'upi_terminal', child: Text('UPI Terminal (Ref ID Required)')),
                          DropdownMenuItem(value: 'card_pos', child: Text('Card POS Machine (Ref ID Required)')),
                          DropdownMenuItem(value: 'cash_desk', child: Text('Cash at Valet Desk')),
                        ],
                        onChanged: (v) => setPayState(() => method = v ?? 'upi_terminal'),
                      ),
                      const SizedBox(height: 10),
                      if (method != 'cash_desk')
                        TextField(
                          controller: refCtrl,
                          decoration: const InputDecoration(labelText: 'POS / UPI Transaction Ref *'),
                        ),
                      if (payErr != null)
                        Padding(
                          padding: const EdgeInsets.only(top: 8),
                          child: Text(payErr!, style: const TextStyle(color: AppTheme.alertCoral, fontSize: 12)),
                        ),
                    ],
                  ),
                  actions: [
                    TextButton(onPressed: () => Navigator.pop(dCtx, false), child: const Text('Cancel')),
                    ElevatedButton(
                      onPressed: () async {
                        try {
                          await ApiService.recordDeskSettlement(
                            ticketId: ticketId,
                            paymentMethod: method,
                            referenceId: refCtrl.text.trim(),
                          );
                          if (dCtx.mounted) Navigator.pop(dCtx, true);
                        } catch (e) {
                          setPayState(() => payErr = e.toString());
                        }
                      },
                      child: const Text('Confirm Settlement'),
                    ),
                  ],
                ),
              ),
            );
            refCtrl.dispose();
            if (ok == true) {
              await loadExtras(setSheetState);
              onUpdated?.call();
            }
          }

          return DraggableScrollableSheet(
            expand: false,
            initialChildSize: 0.88,
            maxChildSize: 0.96,
            minChildSize: 0.5,
            builder: (_, scrollCtrl) => ListView(
              controller: scrollCtrl,
              padding: const EdgeInsets.fromLTRB(18, 14, 18, 28),
              children: [
                Center(
                  child: Container(
                    width: 44,
                    height: 4,
                    decoration: BoxDecoration(color: AppTheme.borderCol(ctx), borderRadius: BorderRadius.circular(4)),
                  ),
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(plate, style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w900)),
                          Text(
                            '$brandModel • $color • $custName',
                            style: TextStyle(fontSize: 13, color: AppTheme.secondaryText(ctx)),
                          ),
                        ],
                      ),
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                      decoration: BoxDecoration(
                        color: AppTheme.statusColor(status).withValues(alpha: 0.16),
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Text(
                        AppTheme.statusLabel(status),
                        style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: AppTheme.statusColor(status)),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),

                // Interactive 3D Car Visualization with Real Part Markers (Phase 5)
                Vehicle3DViewer(
                  brand: brand,
                  model: model,
                  colorName: color,
                  vehicleType: vType,
                  licensePlate: plate,
                  inspectionData: inspectionData,
                ),
                const SizedBox(height: 14),

                // Ticket QR + Metadata Card
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: AppTheme.elevatedBg(ctx).withValues(alpha: 0.45),
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: AppTheme.borderCol(ctx)),
                  ),
                  child: Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(6),
                        decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(10)),
                        child: QrImageView(data: publicUrl, size: 78, backgroundColor: Colors.white),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('Ticket: $ticketUuid', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13)),
                            const SizedBox(height: 4),
                            Text('Zone ${slot['section'] ?? '—'} • ${slot['floor_level'] ?? '—'} • Slot ${slot['slot_number'] ?? 'Pending'}',
                                style: const TextStyle(fontSize: 12)),
                            const SizedBox(height: 4),
                            const Text('Customer generates 6-digit OTP on this QR ticket when requesting pickup.', style: TextStyle(fontSize: 11, color: AppTheme.skyBlue)),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 14),

                // Payment Slip Card (Module 12)
                if (paymentData != null)
                  Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: AppTheme.elevatedBg(ctx).withValues(alpha: 0.35),
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(color: AppTheme.borderCol(ctx)),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text('Payment Slip • ${paymentData!['receipt_number']}',
                                style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13)),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                              decoration: BoxDecoration(
                                color: AppTheme.statusColor((paymentData!['payment_status'] ?? 'pending').toString()).withValues(alpha: 0.16),
                                borderRadius: BorderRadius.circular(8),
                              ),
                              child: Text(
                                (paymentData!['payment_status'] ?? 'pending').toString().toUpperCase(),
                                style: TextStyle(
                                  fontSize: 10.5,
                                  fontWeight: FontWeight.w800,
                                  color: AppTheme.statusColor((paymentData!['payment_status'] ?? 'pending').toString()),
                                ),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Base INR ${paymentData!['amount']} + Tax INR ${paymentData!['tax_amount']} = Total INR ${paymentData!['total_amount']}',
                          style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700),
                        ),
                        const SizedBox(height: 8),
                        Row(
                          children: [
                            Expanded(
                              child: OutlinedButton.icon(
                                onPressed: () => _launchExternalUri(ctx, receiptUrl),
                                icon: const Icon(Icons.receipt_long_rounded, size: 16),
                                label: const Text('Open Slip'),
                              ),
                            ),
                            if (paymentData!['payment_status'] != 'paid') ...[
                              const SizedBox(width: 8),
                              Expanded(
                                child: ElevatedButton.icon(
                                  onPressed: openDeskPaymentDialog,
                                  icon: const Icon(Icons.payments_outlined, size: 16),
                                  label: const Text('Settle Desk POS'),
                                ),
                              ),
                            ],
                          ],
                        ),
                      ],
                    ),
                  ),
                const SizedBox(height: 14),

                // Send Customer Ticket via SMS / WhatsApp
                const Text('Send Secure Web Ticket Link', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w800)),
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
                          ScaffoldMessenger.of(ctx).showSnackBar(const SnackBar(content: Text('Secure ticket link copied')));
                        },
                        icon: const Icon(Icons.copy_rounded, size: 17),
                        label: const Text('Copy Link'),
                      ),
                    ),
                  ],
                ),
                if (deliveryBanner != null) ...[
                  const SizedBox(height: 8),
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: AppTheme.skyBlue.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(deliveryBanner!, style: const TextStyle(fontSize: 12)),
                        if (launchSmsUri != null || launchWaUrl != null)
                          Wrap(
                            spacing: 8,
                            children: [
                              if (launchSmsUri != null)
                                ActionChip(label: const Text('Open SMS App'), onPressed: () => _launchExternalUri(ctx, launchSmsUri!)),
                              if (launchWaUrl != null)
                                ActionChip(label: const Text('Open WhatsApp'), onPressed: () => _launchExternalUri(ctx, launchWaUrl!)),
                            ],
                          ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 16),

                // Before Parking (ENTRY) & After Handover (EXIT) Guided Inspection
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text('ENTRY (${beforePhotos.length}) • EXIT (${afterPhotos.length})',
                        style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w800)),
                    TextButton(
                      onPressed: () => setSheetState(() => showComparison = !showComparison),
                      child: Text(showComparison ? 'Gallery View' : 'Side-by-Side'),
                    ),
                  ],
                ),
                Text(
                  'Match the same 6 ENTRY angles & distance below for AI Exit comparison:',
                  style: TextStyle(fontSize: 11.5, color: AppTheme.mutedCol(ctx)),
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    for (final entry in const [
                      {'key': 'front', 'label': 'Front'},
                      {'key': 'rear', 'label': 'Rear'},
                      {'key': 'left', 'label': 'Left'},
                      {'key': 'right', 'label': 'Right'},
                      {'key': 'bonnet_windshield', 'label': 'Bonnet & Glass'},
                      {'key': 'wheels_tyres', 'label': 'Wheels & Tyres'},
                      {'key': 'damage', 'label': 'Close-Up'},
                    ])
                      Builder(builder: (_) {
                        final k = entry['key']!;
                        final lbl = entry['label']!;
                        final hasEntry = beforePhotos.any((p) => p['angle'] == k);
                        final exitMatch = afterPhotos.cast<Map<String, dynamic>>().where((p) => p['angle'] == k).toList();
                        final hasExit = exitMatch.isNotEmpty;
                        final qWarn = hasExit && exitMatch.last['quality_status'] != null && exitMatch.last['quality_status'] != 'good';
                        return ActionChip(
                          avatar: Icon(
                            hasExit ? (qWarn ? Icons.warning_amber_rounded : Icons.check_circle_rounded) : Icons.add_a_photo_outlined,
                            size: 15,
                            color: hasExit ? (qWarn ? AppTheme.amberWarning : AppTheme.emeraldGreen) : (hasEntry ? AppTheme.skyBlue : null),
                          ),
                          label: Text(
                            hasExit ? '$lbl (EXIT ✓)' : (hasEntry ? 'EXIT: $lbl ★' : 'EXIT: $lbl'),
                            style: const TextStyle(fontSize: 11),
                          ),
                          onPressed: capturingAfter ? null : () => captureInspectionPhoto(angle: k, isEntry: false),
                        );
                      }),
                  ],
                ),
                const SizedBox(height: 10),

                if (showComparison && pairs.isNotEmpty)
                  ...pairs.map((rawPair) {
                    final pair = rawPair as Map<String, dynamic>;
                    final b = pair['before'] as Map<String, dynamic>?;
                    final a = pair['after'] as Map<String, dynamic>?;
                    return Card(
                      margin: const EdgeInsets.only(bottom: 10),
                      child: Padding(
                        padding: const EdgeInsets.all(10),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('Comparison • ${(pair['angle'] ?? '').toString().toUpperCase()}',
                                style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12.5)),
                            const SizedBox(height: 8),
                            Row(
                              children: [
                                Expanded(child: _photoBox(ctx, b, 'BEFORE')),
                                const SizedBox(width: 8),
                                Expanded(child: _photoBox(ctx, a, 'AFTER')),
                              ],
                            ),
                          ],
                        ),
                      ),
                    );
                  })
                else ...[
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text('BEFORE PARKING', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: AppTheme.skyBlue)),
                      TextButton.icon(
                        style: TextButton.styleFrom(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                          minimumSize: Size.zero,
                          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                        ),
                        onPressed: capturingAfter ? null : () => promptCaptureThenCompare(needEntry: true),
                        icon: const Icon(Icons.add_a_photo_outlined, size: 13),
                        label: const Text('Add BEFORE Photo', style: TextStyle(fontSize: 11)),
                      ),
                    ],
                  ),
                  if (beforePhotos.isNotEmpty) ...[
                    const SizedBox(height: 6),
                    _photoStrip(ctx, beforePhotos),
                  ],
                  if (afterPhotos.isNotEmpty) ...[
                    const SizedBox(height: 10),
                    const Text('AFTER HANDOVER', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: AppTheme.emeraldGreen)),
                    const SizedBox(height: 6),
                    _photoStrip(ctx, afterPhotos),
                  ],
                ],

                const SizedBox(height: 12),
                if (beforePhotos.isEmpty || afterPhotos.isEmpty)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Text(
                      beforePhotos.isEmpty
                          ? 'Step 1: Add at least 1 BEFORE photo to inspect vehicle condition.'
                          : 'Tap any EXIT angle above (or tap below) to capture an AFTER photo and generate the AI Comparison Report.',
                      style: TextStyle(fontSize: 11.5, color: AppTheme.skyBlue, fontWeight: FontWeight.w600),
                    ),
                  ),
                Row(
                  children: [
                    Expanded(
                      child: ElevatedButton.icon(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: (beforePhotos.isNotEmpty && afterPhotos.isNotEmpty)
                              ? AppTheme.electricBlue
                              : AppTheme.elevatedBg(ctx),
                        ),
                        onPressed: (comparing || capturingAfter)
                            ? null
                            : () async {
                                if (beforePhotos.isEmpty) {
                                  await promptCaptureThenCompare(needEntry: true);
                                  return;
                                }
                                if (afterPhotos.isEmpty) {
                                  await promptCaptureThenCompare(needEntry: false);
                                  return;
                                }
                                await runAutoComparison(setSheetState);
                              },
                        icon: comparing
                            ? const SizedBox(width: 15, height: 15, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                            : const Icon(Icons.auto_awesome_rounded, size: 17),
                        label: Text(
                          comparing
                              ? 'Analyzing ENTRY vs EXIT...'
                              : (beforePhotos.isEmpty
                                  ? 'Capture BEFORE Photo First'
                                  : (afterPhotos.isEmpty
                                      ? 'Capture AFTER Photo & Run AI Report'
                                      : 'Run AI Damage Comparison Report')),
                        ),
                      ),
                    ),
                  ],
                ),

                if (comparisonReport != null && comparisonReport!['has_report'] == true) ...[
                  const SizedBox(height: 12),
                  Builder(builder: (_) {
                    final rep = comparisonReport!;
                    final st = (rep['overall_status'] ?? 'NO NEW DAMAGE DETECTED').toString();
                    final stUpper = st.toUpperCase();
                    final isNew = stUpper.contains('NEW DAMAGE') && !stUpper.contains('NO NEW DAMAGE');
                    final isExisting = stUpper.contains('EXISTING');
                    final isUncertain = stUpper.contains('UNCERTAIN') || stUpper.contains('INCONCLUSIVE');
                    final badgeColor = isNew
                        ? AppTheme.alertCoral
                        : (isExisting ? AppTheme.amberWarning : (isUncertain ? AppTheme.textMuted : AppTheme.emeraldGreen));
                    final isConfirmed = rep['confirmed'] == true;
                    return Container(
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        color: AppTheme.elevatedBg(ctx).withValues(alpha: 0.45),
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: badgeColor.withValues(alpha: 0.65)),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Icon(Icons.fact_check_rounded, color: badgeColor, size: 18),
                              const SizedBox(width: 6),
                              const Expanded(
                                child: Text('AI Damage Comparison Report', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 13.5)),
                              ),
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                                decoration: BoxDecoration(color: badgeColor.withValues(alpha: 0.16), borderRadius: BorderRadius.circular(8)),
                                child: Text(st, style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: badgeColor)),
                              ),
                            ],
                          ),
                          const SizedBox(height: 10),
                          Text(
                            (rep['report_text'] ?? '').toString(),
                            style: const TextStyle(fontSize: 11.5, fontFamily: 'monospace', height: 1.38),
                          ),
                          const SizedBox(height: 10),
                          if (isConfirmed)
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                              decoration: BoxDecoration(
                                color: AppTheme.emeraldGreen.withValues(alpha: 0.14),
                                borderRadius: BorderRadius.circular(10),
                              ),
                              child: Row(
                                children: [
                                  const Icon(Icons.verified_rounded, size: 15, color: AppTheme.emeraldGreen),
                                  const SizedBox(width: 6),
                                  Expanded(
                                    child: Text(
                                      'Confirmed by ${rep['confirmed_by_employee_id'] ?? 'Staff'}',
                                      style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w800, color: AppTheme.emeraldGreen),
                                    ),
                                  ),
                                ],
                              ),
                            )
                          else
                            SizedBox(
                              width: double.infinity,
                              child: OutlinedButton.icon(
                                onPressed: confirmingReport
                                    ? null
                                    : () async {
                                        setSheetState(() => confirmingReport = true);
                                        try {
                                          final confirmed = await ApiService.confirmDamageComparisonReport(ticketId);
                                          if (ctx.mounted) {
                                            setSheetState(() {
                                              comparisonReport = confirmed;
                                              confirmingReport = false;
                                            });
                                            ScaffoldMessenger.of(ctx).showSnackBar(
                                              const SnackBar(content: Text('Inspection comparison report reviewed & saved.')),
                                            );
                                          }
                                        } catch (e) {
                                          if (ctx.mounted) {
                                            setSheetState(() => confirmingReport = false);
                                            ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text(e.toString())));
                                          }
                                        }
                                      },
                                icon: const Icon(Icons.check_circle_outline_rounded, size: 17),
                                label: Text(confirmingReport ? 'Confirming...' : 'Review & Confirm Inspection Report'),
                              ),
                            ),
                        ],
                      ),
                    );
                  }),
                ],

                const SizedBox(height: 16),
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
                              builder: (_) => LiveMapScreen(ticketId: ticketId, ticketUuid: ticketUuid, vehiclePlate: plate),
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
                          icon: const Icon(Icons.verified_user_rounded, size: 18),
                          label: const Text('OTP Handover'),
                          onPressed: () async {
                            if (afterPhotos.isEmpty || comparisonReport == null || comparisonReport!['has_report'] != true) {
                              final action = await showDialog<String>(
                                context: ctx,
                                builder: (dCtx) => AlertDialog(
                                  backgroundColor: AppTheme.cardBg(dCtx),
                                  title: const Text('AFTER Inspection Check'),
                                  content: Text(
                                    afterPhotos.isEmpty
                                        ? 'No AFTER (EXIT) photo has been captured yet for Before vs After AI comparison.'
                                        : 'AFTER photos exist, but the AI Damage Comparison Report has not been generated yet.',
                                  ),
                                  actions: [
                                    TextButton(
                                      onPressed: () => Navigator.pop(dCtx, 'skip'),
                                      child: const Text('Continue to OTP'),
                                    ),
                                    ElevatedButton(
                                      onPressed: () => Navigator.pop(dCtx, 'inspect'),
                                      child: Text(afterPhotos.isEmpty ? 'Capture AFTER & Compare' : 'Run AI Report Now'),
                                    ),
                                  ],
                                ),
                              );
                              if (action == null) return;
                              if (action == 'inspect') {
                                if (afterPhotos.isEmpty) {
                                  await promptCaptureThenCompare(needEntry: false);
                                } else {
                                  await runAutoComparison(setSheetState);
                                }
                                return;
                              }
                            }
                            if (!ctx.mounted) return;
                            final ok = await showHandoverVerificationDialog(
                              ctx,
                              ticketId: ticketId,
                              plate: plate,
                              customerName: custName,
                              ticketUuid: ticketUuid,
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

Widget _photoStrip(BuildContext ctx, List<dynamic> list) {
  return SizedBox(
    height: 110,
    child: ListView.separated(
      scrollDirection: Axis.horizontal,
      itemCount: list.length,
      separatorBuilder: (_, __) => const SizedBox(width: 8),
      itemBuilder: (_, idx) => SizedBox(width: 138, child: _photoBox(ctx, list[idx] as Map<String, dynamic>, null)),
    ),
  );
}

Widget _photoBox(BuildContext ctx, Map<String, dynamic>? img, String? badgeLabel) {
  if (img == null) {
    return Container(
      height: 105,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppTheme.borderCol(ctx)),
      ),
      child: Text('No $badgeLabel photo', style: TextStyle(fontSize: 11, color: AppTheme.mutedCol(ctx))),
    );
  }
  final rawPath = (img['url'] ?? img['file_path'] ?? '').toString();
  final fullUrl = rawPath.startsWith('http') ? rawPath : '${_serverOrigin()}$rawPath';
  return Container(
    height: 105,
    decoration: BoxDecoration(
      borderRadius: BorderRadius.circular(12),
      border: Border.all(color: AppTheme.borderCol(ctx)),
    ),
    clipBehavior: Clip.antiAlias,
    child: Stack(
      fit: StackFit.expand,
      children: [
        Image.network(
          fullUrl,
          fit: BoxFit.cover,
          errorBuilder: (_, __, ___) => const Center(child: Icon(Icons.image_not_supported)),
        ),
        Positioned(
          bottom: 5,
          left: 5,
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
            decoration: BoxDecoration(color: Colors.black.withValues(alpha: 0.72), borderRadius: BorderRadius.circular(6)),
            child: Text(
              badgeLabel != null ? '$badgeLabel • ${(img['angle'] ?? '').toString().toUpperCase()}' : (img['angle'] ?? '').toString().toUpperCase(),
              style: const TextStyle(fontSize: 9.5, fontWeight: FontWeight.w800, color: AppTheme.skyBlue),
            ),
          ),
        ),
      ],
    ),
  );
}
