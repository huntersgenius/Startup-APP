import 'dart:async';

import 'package:flutter/material.dart';

import '../main.dart';
import '../models/models.dart';
import '../widgets/common.dart';
import 'result_screen.dart';

/// The exam itself.
///
/// Everything here runs against locally cached data. Once the paper has been
/// downloaded the screen never touches the network again until submission, so
/// losing signal mid-exam changes nothing the student can see.
class ExamScreen extends StatefulWidget {
  const ExamScreen({super.key, required this.attempt});

  final Attempt attempt;

  @override
  State<ExamScreen> createState() => _ExamScreenState();
}

class _ExamScreenState extends State<ExamScreen> {
  final _controller = PageController();
  Timer? _ticker;
  int _index = 0;
  Duration _remaining = Duration.zero;
  bool _submitting = false;

  @override
  void initState() {
    super.initState();
    _tick();
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) => _tick());
  }

  void _tick() {
    // The deadline is server-issued and absolute, so the countdown survives
    // the app being backgrounded or killed and reopened.
    final left = widget.attempt.deadlineAt.difference(DateTime.now());
    if (!mounted) return;
    setState(() => _remaining = left.isNegative ? Duration.zero : left);
    if (left.isNegative && !_submitting) _submit(auto: true);
  }

  @override
  void dispose() {
    _ticker?.cancel();
    _controller.dispose();
    super.dispose();
  }

  Future<void> _submit({bool auto = false}) async {
    final state = AppScope.of(context);
    if (_submitting) return;

    if (!auto) {
      final unanswered = widget.attempt.items
          .where((i) => state.answers[i.sortOrder] == null)
          .length;
      final confirmed = await showDialog<bool>(
            context: context,
            builder: (context) => AlertDialog(
              title: const Text('Testni yakunlash'),
              content: Text(unanswered == 0
                  ? 'Barcha savollarga javob berdingiz. Yakunlaymizmi?'
                  : '$unanswered ta savol javobsiz qoldi. Baribir yakunlaymizmi?'),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(context, false), child: const Text('Yoʻq')),
                FilledButton(
                    onPressed: () => Navigator.pop(context, true), child: const Text('Yakunlash')),
              ],
            ),
          ) ??
          false;
      if (!confirmed) return;
    }

    setState(() => _submitting = true);
    _ticker?.cancel();

    final result = await state.submitActiveAttempt();
    if (!mounted) return;

    if (result != null) {
      Navigator.of(context).pushReplacement(
        MaterialPageRoute(builder: (_) => ResultScreen(result: result)),
      );
      return;
    }

    // Upload did not go out. The answers are already on disk and flagged for
    // retry, so this is information, not a failure the student must act on.
    Navigator.of(context).pop();
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        duration: Duration(seconds: 6),
        content: Text(
          'Javoblaringiz saqlandi. Internet paydo boʻlishi bilan avtomatik yuboriladi.',
        ),
      ),
    );
  }

  String get _clock {
    final m = _remaining.inMinutes.toString().padLeft(2, '0');
    final s = (_remaining.inSeconds % 60).toString().padLeft(2, '0');
    return '$m:$s';
  }

  @override
  Widget build(BuildContext context) {
    final state = AppScope.of(context);
    final theme = Theme.of(context);
    final items = widget.attempt.items;
    final answered = items.where((i) => state.answers[i.sortOrder] != null).length;
    final urgent = _remaining.inMinutes < 5;

    return PopScope(
      // Leaving is allowed — the paper is safe on disk — but never silently.
      canPop: false,
      onPopInvokedWithResult: (didPop, _) async {
        if (didPop) return;
        final leave = await showDialog<bool>(
              context: context,
              builder: (context) => AlertDialog(
                title: const Text('Testdan chiqasizmi?'),
                content: const Text(
                    'Javoblaringiz saqlanadi va vaqt tugamaguncha davom ettirishingiz mumkin.'),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(context, false),
                      child: const Text('Davom etish')),
                  TextButton(
                      onPressed: () => Navigator.pop(context, true), child: const Text('Chiqish')),
                ],
              ),
            ) ??
            false;
        if (leave && context.mounted) Navigator.of(context).pop();
      },
      child: Scaffold(
        appBar: AppBar(
          title: Text('${_index + 1} / ${items.length}'),
          actions: [
            Center(
              child: Container(
                margin: const EdgeInsets.only(right: 12),
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: urgent ? theme.colorScheme.errorContainer : theme.colorScheme.surfaceContainerHighest,
                  borderRadius: BorderRadius.circular(999),
                ),
                child: Text(
                  _clock,
                  style: theme.textTheme.labelLarge?.copyWith(
                    fontFeatures: const [],
                    color: urgent ? theme.colorScheme.onErrorContainer : null,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
            ),
          ],
          bottom: PreferredSize(
            preferredSize: const Size.fromHeight(4),
            child: LinearProgressIndicator(value: items.isEmpty ? 0 : answered / items.length),
          ),
        ),
        body: Column(
          children: [
            if (!state.online)
              const Padding(padding: EdgeInsets.fromLTRB(16, 12, 16, 0), child: OfflineBanner()),
            Expanded(
              child: PageView.builder(
                controller: _controller,
                itemCount: items.length,
                onPageChanged: (i) => setState(() => _index = i),
                itemBuilder: (context, i) => _QuestionPage(
                  item: items[i],
                  selected: state.answers[items[i].sortOrder],
                  onSelect: (optionId) => state.answerQuestion(items[i].sortOrder, optionId),
                ),
              ),
            ),
            _Navigator(
              items: items,
              index: _index,
              answers: state.answers,
              submitting: _submitting,
              onJump: (i) {
                _controller.jumpToPage(i);
                setState(() => _index = i);
              },
              onSubmit: _submit,
            ),
          ],
        ),
      ),
    );
  }
}

class _QuestionPage extends StatelessWidget {
  const _QuestionPage({required this.item, required this.selected, required this.onSelect});

  final AttemptItem item;
  final int? selected;
  final void Function(int?) onSelect;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Row(
          children: [
            MetaChip(icon: Icons.folder_outlined, label: item.topicName),
            const SizedBox(width: 6),
            MetaChip(icon: Icons.star_outline, label: '${fmt(item.points)} ball'),
          ],
        ),
        const SizedBox(height: 16),
        Text(item.stem, style: theme.textTheme.titleMedium?.copyWith(height: 1.4)),
        const SizedBox(height: 20),
        for (final option in item.options)
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: _OptionTile(
              option: option,
              selected: selected == option.id,
              // Tapping the chosen option again clears it: leaving a question
              // blank has to be as easy as answering it.
              onTap: () => onSelect(selected == option.id ? null : option.id),
            ),
          ),
        if (selected != null)
          TextButton.icon(
            onPressed: () => onSelect(null),
            icon: const Icon(Icons.backspace_outlined, size: 16),
            label: const Text('Javobni tozalash'),
          ),
      ],
    );
  }
}

class _OptionTile extends StatelessWidget {
  const _OptionTile({required this.option, required this.selected, required this.onTap});

  final AnswerOption option;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(12),
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: selected ? theme.colorScheme.primaryContainer : null,
          border: Border.all(
            color: selected ? theme.colorScheme.primary : theme.colorScheme.outlineVariant,
            width: selected ? 2 : 1,
          ),
          borderRadius: BorderRadius.circular(12),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 26,
              height: 26,
              alignment: Alignment.center,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: selected ? theme.colorScheme.primary : theme.colorScheme.surfaceContainerHighest,
              ),
              child: Text(
                option.label,
                style: TextStyle(
                  fontWeight: FontWeight.w700,
                  fontSize: 12,
                  color: selected ? theme.colorScheme.onPrimary : theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(child: Text(option.text, style: theme.textTheme.bodyLarge)),
          ],
        ),
      ),
    );
  }
}

/// Question grid + submit. Answered questions are filled so a student can see
/// at a glance what they still owe — the same affordance as a paper answer
/// sheet.
class _Navigator extends StatelessWidget {
  const _Navigator({
    required this.items,
    required this.index,
    required this.answers,
    required this.submitting,
    required this.onJump,
    required this.onSubmit,
  });

  final List<AttemptItem> items;
  final int index;
  final Map<int, int?> answers;
  final bool submitting;
  final void Function(int) onJump;
  final Future<void> Function() onSubmit;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      padding: const EdgeInsets.fromLTRB(12, 10, 12, 12),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        border: Border(top: BorderSide(color: theme.colorScheme.outlineVariant)),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          SizedBox(
            height: 36,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              itemCount: items.length,
              separatorBuilder: (_, __) => const SizedBox(width: 6),
              itemBuilder: (context, i) {
                final answered = answers[items[i].sortOrder] != null;
                final current = i == index;
                return InkWell(
                  onTap: () => onJump(i),
                  borderRadius: BorderRadius.circular(8),
                  child: Container(
                    width: 34,
                    alignment: Alignment.center,
                    decoration: BoxDecoration(
                      color: answered
                          ? theme.colorScheme.primary
                          : theme.colorScheme.surfaceContainerHighest,
                      border: current ? Border.all(color: theme.colorScheme.onSurface, width: 2) : null,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Text(
                      '${i + 1}',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: answered
                            ? theme.colorScheme.onPrimary
                            : theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ),
                );
              },
            ),
          ),
          const SizedBox(height: 10),
          FilledButton(
            onPressed: submitting ? null : onSubmit,
            child: submitting
                ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2))
                : const Text('Yakunlash'),
          ),
        ],
      ),
    );
  }
}
