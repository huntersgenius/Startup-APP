import 'package:flutter/material.dart';

import '../models/models.dart';

/// Trim trailing zeros so 1.10 reads as 1.1 and 33.00 as 33 — exam scores are
/// quoted the way DTM quotes them, not with fixed decimals.
String fmt(double value) {
  final text = value.toStringAsFixed(2);
  return text.replaceFirst(RegExp(r'\.?0+$'), '');
}

String formatSum(int uzs) {
  final digits = uzs.toString();
  final buffer = StringBuffer();
  for (var i = 0; i < digits.length; i++) {
    if (i > 0 && (digits.length - i) % 3 == 0) buffer.write(' ');
    buffer.write(digits[i]);
  }
  return '$buffer soʻm';
}

class CreditChip extends StatelessWidget {
  const CreditChip({super.key, required this.credits});

  final int credits;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: theme.colorScheme.secondaryContainer,
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text('$credits ta test',
          style: theme.textTheme.labelMedium
              ?.copyWith(color: theme.colorScheme.onSecondaryContainer)),
    );
  }
}

class MetaChip extends StatelessWidget {
  const MetaChip({super.key, required this.icon, required this.label});

  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        border: Border.all(color: theme.colorScheme.outlineVariant),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: theme.colorScheme.onSurfaceVariant),
          const SizedBox(width: 4),
          Text(label, style: theme.textTheme.labelSmall),
        ],
      ),
    );
  }
}

/// Colour and wording for the three readiness states.
///
/// Borderline is amber rather than green on purpose: the product's job is to
/// stop a student paying 556,200 soʻm on a coin-flip.
({Color bg, Color fg, String label}) verdictStyle(BuildContext context, Verdict verdict) {
  final dark = Theme.of(context).brightness == Brightness.dark;
  return switch (verdict) {
    Verdict.ready => (
        bg: dark ? const Color(0xFF11351F) : const Color(0xFFDCF5E6),
        fg: dark ? const Color(0xFF6EE7A0) : const Color(0xFF0B6B36),
        label: 'TAYYOR',
      ),
    Verdict.borderline => (
        bg: dark ? const Color(0xFF3A2C08) : const Color(0xFFFDF0D2),
        fg: dark ? const Color(0xFFFBBF24) : const Color(0xFF8A5200),
        label: 'CHEGARADA',
      ),
    Verdict.notReady => (
        bg: dark ? const Color(0xFF3B1414) : const Color(0xFFFBE0DE),
        fg: dark ? const Color(0xFFF87171) : const Color(0xFF9F1F17),
        label: 'TAYYOR EMAS',
      ),
  };
}

class VerdictBadge extends StatelessWidget {
  const VerdictBadge({super.key, required this.verdict, this.large = false});

  final Verdict verdict;
  final bool large;

  @override
  Widget build(BuildContext context) {
    final style = verdictStyle(context, verdict);
    return Container(
      padding: EdgeInsets.symmetric(horizontal: large ? 16 : 10, vertical: large ? 8 : 4),
      decoration: BoxDecoration(color: style.bg, borderRadius: BorderRadius.circular(999)),
      child: Text(
        style.label,
        style: TextStyle(
          color: style.fg,
          fontWeight: FontWeight.w700,
          fontSize: large ? 16 : 11,
          letterSpacing: .4,
        ),
      ),
    );
  }
}

class OfflineBanner extends StatelessWidget {
  const OfflineBanner({super.key});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: theme.colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(10),
      ),
      child: Row(
        children: [
          Icon(Icons.cloud_off_outlined, size: 18, color: theme.colorScheme.onSurfaceVariant),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              'Oflayn rejim. Boshlangan testni yechishda davom etishingiz mumkin.',
              style: theme.textTheme.bodySmall,
            ),
          ),
        ],
      ),
    );
  }
}

/// Horizontal score bar with the pass mark drawn on it.
///
/// Showing where the line sits is the whole point — a bare percentage does not
/// tell a student whether they would have passed.
class ScoreBar extends StatelessWidget {
  const ScoreBar({
    super.key,
    required this.value,
    required this.max,
    required this.passMark,
    this.color,
  });

  final double value;
  final double max;
  final double passMark;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final fill = (max <= 0 ? 0.0 : value / max).clamp(0.0, 1.0);
    final markAt = (max <= 0 ? 0.0 : passMark / max).clamp(0.0, 1.0);

    return LayoutBuilder(
      builder: (context, constraints) {
        final width = constraints.maxWidth;
        return SizedBox(
          height: 14,
          child: Stack(
            children: [
              Container(
                decoration: BoxDecoration(
                  color: theme.colorScheme.surfaceContainerHighest,
                  borderRadius: BorderRadius.circular(7),
                ),
              ),
              FractionallySizedBox(
                widthFactor: fill,
                child: Container(
                  decoration: BoxDecoration(
                    color: color ?? theme.colorScheme.primary,
                    borderRadius: BorderRadius.circular(7),
                  ),
                ),
              ),
              Positioned(
                left: (width * markAt).clamp(0.0, width - 2),
                child: Container(width: 2, height: 14, color: theme.colorScheme.onSurface),
              ),
            ],
          ),
        );
      },
    );
  }
}
