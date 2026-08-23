import 'dart:async';

import 'package:flutter/material.dart';

import '../main.dart';
import '../models/models.dart';
import '../services/api.dart';
import '../widgets/common.dart';

/// The paywall.
///
/// Framed against the 556,200 soʻm the real exam costs, because that
/// comparison is the entire pitch — and because no student in this market
/// evaluates an app price in the abstract.
const _realExamFeeUzs = 556200;

Future<void> showPacksSheet(BuildContext context) {
  return showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (_) => const _PacksSheet(),
  );
}

class _PacksSheet extends StatefulWidget {
  const _PacksSheet();

  @override
  State<_PacksSheet> createState() => _PacksSheetState();
}

class _PacksSheetState extends State<_PacksSheet> {
  int? _busyPackId;

  Future<void> _buy(Pack pack, String provider) async {
    final state = AppScope.of(context);
    setState(() => _busyPackId = pack.id);
    try {
      final order = await state.checkout(pack.id, provider);
      if (!mounted) return;

      if (provider == 'mock') {
        // Dev-only path so the purchase loop is exercisable without a
        // merchant contract.
        await state.settleMock(order['order_id'] as int);
        if (!mounted) return;
        Navigator.pop(context);
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('${pack.mockCredits} ta test qoʻshildi.')),
        );
        return;
      }

      // Payme and Click both hand off to a hosted checkout page; the credits
      // land when their callback confirms settlement, not when we return here.
      Navigator.pop(context);
      unawaited(showDialog<void>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(provider == 'payme' ? 'Payme' : 'Click'),
          content: SelectableText(
            'Toʻlov sahifasi:\n\n${order['checkout_url']}\n\n'
            'Toʻlov tasdiqlangach, testlar avtomatik qoʻshiladi.',
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context), child: const Text('Yopish')),
          ],
        ),
      ));
    } on ApiException catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } on OfflineException {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Toʻlov uchun internet kerak.')),
      );
    } finally {
      if (mounted) setState(() => _busyPackId = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final theme = Theme.of(context);

    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('Sinov testlari', style: theme.textTheme.titleLarge),
            const SizedBox(height: 6),
            Text(
              'Milliy sertifikat imtihoni ${formatSum(_realExamFeeUzs)} turadi. '
              'Uning bir necha foiziga tayyorligingizni oldindan bilib oling.',
              style: theme.textTheme.bodySmall
                  ?.copyWith(color: theme.colorScheme.onSurfaceVariant, height: 1.4),
            ),
            const SizedBox(height: 16),
            for (final pack in state.packs) _PackTile(
              pack: pack,
              busy: _busyPackId == pack.id,
              onBuy: (provider) => _buy(pack, provider),
            ),
          ],
        ),
      ),
    );
  }
}

class _PackTile extends StatelessWidget {
  const _PackTile({required this.pack, required this.busy, required this.onBuy});

  final Pack pack;
  final bool busy;
  final void Function(String provider) onBuy;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final shareOfExam = pack.priceUzs / _realExamFeeUzs * 100;

    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(pack.title, style: theme.textTheme.titleSmall),
                      const SizedBox(height: 2),
                      Text(
                        '${formatSum(pack.pricePerMockUzs)} / test '
                        '· imtihon narxining ${shareOfExam.toStringAsFixed(1)}%',
                        style: theme.textTheme.bodySmall
                            ?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                      ),
                    ],
                  ),
                ),
                Text(formatSum(pack.priceUzs),
                    style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
              ],
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: FilledButton(
                    onPressed: busy ? null : () => onBuy('payme'),
                    style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(42)),
                    child: busy
                        ? const SizedBox(
                            height: 16, width: 16, child: CircularProgressIndicator(strokeWidth: 2))
                        : const Text('Payme'),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: FilledButton.tonal(
                    onPressed: busy ? null : () => onBuy('click'),
                    style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(42)),
                    child: const Text('Click'),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
