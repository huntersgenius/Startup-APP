import 'dart:async';

import 'package:flutter/material.dart';

import '../main.dart';
import '../models/models.dart';
import '../services/api.dart';
import '../widgets/common.dart';
import 'exam_screen.dart';
import 'packs_sheet.dart';
import 'result_screen.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final theme = Theme.of(context);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Tayyor'),
        actions: [
          Center(child: CreditChip(credits: state.credits)),
          PopupMenuButton<String>(
            onSelected: (value) {
              if (value == 'uz' || value == 'ru') {
                state.setLocale(value);
              } else if (value == 'signout') {
                state.signOut();
              }
            },
            itemBuilder: (context) => [
              const PopupMenuItem(value: 'uz', child: Text("O'zbekcha")),
              const PopupMenuItem(value: 'ru', child: Text('Русский')),
              const PopupMenuDivider(),
              const PopupMenuItem(value: 'signout', child: Text('Chiqish')),
            ],
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: state.refresh,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (!state.online) const OfflineBanner(),
            if (state.activeAttempt != null) _ResumeCard(attempt: state.activeAttempt!),
            Text('Sinov testlari', style: theme.textTheme.titleMedium),
            const SizedBox(height: 8),
            for (final exam in state.exams) _ExamCard(exam: exam),
            const SizedBox(height: 20),
            if (state.history.isNotEmpty) ...[
              Text('Tarix', style: theme.textTheme.titleMedium),
              const SizedBox(height: 8),
              for (final row in state.history) _HistoryTile(row: row),
            ],
            const SizedBox(height: 20),
            OutlinedButton.icon(
              onPressed: () => showPacksSheet(context),
              icon: const Icon(Icons.add_shopping_cart_outlined),
              label: const Text('Sinov testlari sotib olish'),
            ),
          ],
        ),
      ),
    );
  }
}

class _ResumeCard extends StatelessWidget {
  const _ResumeCard({required this.attempt});

  final Attempt attempt;

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final theme = Theme.of(context);
    final expired = DateTime.now().isAfter(attempt.deadlineAt);

    return Card(
      color: theme.colorScheme.tertiaryContainer,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(expired ? 'Tugallanmagan test' : 'Davom etayotgan test',
                style: theme.textTheme.titleSmall),
            const SizedBox(height: 4),
            Text(attempt.templateTitle, style: theme.textTheme.bodyMedium),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute(builder: (_) => ExamScreen(attempt: attempt)),
              ),
              child: Text(expired ? 'Yakunlash va yuborish' : 'Davom etish'),
            ),
            if (state.uploading)
              const Padding(
                padding: EdgeInsets.only(top: 8),
                child: Text('Javoblar yuborilmoqda…'),
              ),
          ],
        ),
      ),
    );
  }
}

class _ExamCard extends StatefulWidget {
  const _ExamCard({required this.exam});

  final ExamTemplate exam;

  @override
  State<_ExamCard> createState() => _ExamCardState();
}

class _ExamCardState extends State<_ExamCard> {
  bool _busy = false;

  Future<void> _start() async {
    final state = AppScope.of(context);
    setState(() => _busy = true);
    try {
      final attempt = await state.startAttempt(widget.exam.id);
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(builder: (_) => ExamScreen(attempt: attempt)),
      );
    } on ApiException catch (e) {
      if (!mounted) return;
      if (e.isPaymentRequired) {
        // The paywall is a sales moment, not an error dialog. Not awaited:
        // the sheet outlives this handler.
        unawaited(showPacksSheet(context));
      } else {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      }
    } on OfflineException {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Testni boshlash uchun internet kerak. Test davomida esa shart emas.'),
        ),
      );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final exam = widget.exam;
    final theme = Theme.of(context);
    final state = AppScope.of(context);
    final blocked = state.activeAttempt != null;

    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(exam.title, style: theme.textTheme.titleSmall),
            const SizedBox(height: 8),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                MetaChip(icon: Icons.help_outline, label: '${exam.questionCount} savol'),
                MetaChip(
                    icon: Icons.timer_outlined, label: '${exam.durationSeconds ~/ 60} daqiqa'),
                MetaChip(icon: Icons.flag_outlined, label: 'oʻtish ${fmt(exam.passPoints)} ball'),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              exam.blocks.map((b) => '${b.subject.name} (${b.questionCount})').join(' · '),
              style: theme.textTheme.bodySmall
                  ?.copyWith(color: theme.colorScheme.onSurfaceVariant),
            ),
            const SizedBox(height: 12),
            FilledButton.tonal(
              onPressed: _busy || blocked ? null : _start,
              child: _busy
                  ? const SizedBox(
                      height: 18, width: 18, child: CircularProgressIndicator(strokeWidth: 2))
                  : Text(state.credits > 0 ? 'Boshlash (1 ta test)' : 'Sotib olish kerak'),
            ),
          ],
        ),
      ),
    );
  }
}

class _HistoryTile extends StatelessWidget {
  const _HistoryTile({required this.row});

  final AttemptSummary row;

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        title: Text(row.templateTitle, maxLines: 1, overflow: TextOverflow.ellipsis),
        subtitle: Text(
          row.rawPoints == null
              ? row.status
              : '${fmt(row.rawPoints!)} / ${fmt(row.maxPoints)} · ${row.percent?.toStringAsFixed(0)}%',
        ),
        trailing: row.verdict == null ? null : VerdictBadge(verdict: verdictFromString(row.verdict!)),
        onTap: row.verdict == null
            ? null
            : () async {
                try {
                  final result = await state.api.result(row.id);
                  if (!context.mounted) return;
                  Navigator.of(context)
                      .push(MaterialPageRoute(builder: (_) => ResultScreen(result: result)));
                } on Exception {
                  if (!context.mounted) return;
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text('Natijani yuklab boʻlmadi.')),
                  );
                }
              },
      ),
    );
  }
}
