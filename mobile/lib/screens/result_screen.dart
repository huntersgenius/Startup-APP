import 'package:flutter/material.dart';

import '../models/models.dart';
import '../widgets/common.dart';

/// The payoff screen.
///
/// Ordered by what a student actually needs, in order: am I ready, how close
/// am I to the line, which topics are costing me, and only then the per-question
/// review.
class ResultScreen extends StatelessWidget {
  const ResultScreen({super.key, required this.result});

  final AttemptResult result;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final style = verdictStyle(context, result.verdict);

    return Scaffold(
      appBar: AppBar(title: const Text('Natija')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(20),
            decoration: BoxDecoration(color: style.bg, borderRadius: BorderRadius.circular(16)),
            child: Column(
              children: [
                VerdictBadge(verdict: result.verdict, large: true),
                const SizedBox(height: 16),
                Text.rich(
                  TextSpan(children: [
                    TextSpan(
                      text: fmt(result.rawPoints),
                      style: theme.textTheme.displaySmall
                          ?.copyWith(fontWeight: FontWeight.w700, color: style.fg),
                    ),
                    TextSpan(
                      text: ' / ${fmt(result.maxPoints)} ball',
                      style: theme.textTheme.titleMedium?.copyWith(color: style.fg),
                    ),
                  ]),
                ),
                const SizedBox(height: 4),
                Text('${result.correctCount} / ${result.questionCount} toʻgʻri',
                    style: theme.textTheme.bodyMedium?.copyWith(color: style.fg)),
                const SizedBox(height: 16),
                ScoreBar(
                  value: result.rawPoints,
                  max: result.maxPoints,
                  passMark: result.passPoints,
                  color: style.fg,
                ),
                const SizedBox(height: 6),
                Text('| oʻtish chegarasi ${fmt(result.passPoints)} ball',
                    style: theme.textTheme.bodySmall?.copyWith(color: style.fg)),
                const SizedBox(height: 16),
                Text(
                  result.verdictMessage,
                  textAlign: TextAlign.center,
                  style: theme.textTheme.bodyMedium?.copyWith(color: style.fg, height: 1.4),
                ),
              ],
            ),
          ),
          if (result.status == 'expired')
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Text(
                'Diqqat: test belgilangan vaqtdan kech yakunlandi.',
                style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.error),
              ),
            ),

          const SizedBox(height: 20),
          _Section(
            title: 'Prognoz',
            child: Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('${fmt(result.predictedPoints)} ball',
                              style: theme.textTheme.headlineSmall
                                  ?.copyWith(fontWeight: FontWeight.w700)),
                          const SizedBox(height: 4),
                          Text(
                            'Soʻnggi urinishlaringiz asosida hisoblangan kutilayotgan ball.',
                            style: theme.textTheme.bodySmall
                                ?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),

          if (result.weakestTopics.isNotEmpty)
            _Section(
              title: 'Avval shu mavzularni mustahkamlang',
              child: Column(
                children: [
                  for (final topic in result.weakestTopics)
                    Card(
                      margin: const EdgeInsets.only(bottom: 8),
                      child: ListTile(
                        leading: CircleAvatar(
                          backgroundColor: theme.colorScheme.errorContainer,
                          child: Text('${topic.percent.toStringAsFixed(0)}%',
                              style: TextStyle(
                                  fontSize: 11,
                                  fontWeight: FontWeight.w700,
                                  color: theme.colorScheme.onErrorContainer)),
                        ),
                        title: Text(topic.name),
                        subtitle: Text('${topic.correct} / ${topic.total} toʻgʻri'),
                      ),
                    ),
                ],
              ),
            ),

          _Section(
            title: 'Fanlar boʻyicha',
            child: Column(
              children: [
                for (final row in result.bySubject)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Expanded(child: Text(row.name, style: theme.textTheme.bodyMedium)),
                            Text('${fmt(row.pointsEarned)} / ${fmt(row.pointsPossible)}',
                                style: theme.textTheme.bodySmall),
                          ],
                        ),
                        const SizedBox(height: 6),
                        ScoreBar(
                            value: row.pointsEarned,
                            max: row.pointsPossible,
                            passMark: row.pointsPossible),
                      ],
                    ),
                  ),
              ],
            ),
          ),

          if (result.review.isNotEmpty)
            _Section(
              title: 'Savollar tahlili',
              child: Column(
                children: [for (final item in result.review) _ReviewCard(item: item)],
              ),
            ),

          const SizedBox(height: 12),
          FilledButton(
            onPressed: () => Navigator.of(context).popUntil((route) => route.isFirst),
            child: const Text('Bosh sahifaga'),
          ),
        ],
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const _Section({required this.title, required this.child});

  final String title;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 10),
          child,
        ],
      ),
    );
  }
}

class _ReviewCard extends StatelessWidget {
  const _ReviewCard({required this.item});

  final ReviewItem item;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ExpansionTile(
        shape: const Border(),
        collapsedShape: const Border(),
        leading: Icon(
          item.isCorrect ? Icons.check_circle_outline : Icons.cancel_outlined,
          color: item.isCorrect ? Colors.green.shade600 : theme.colorScheme.error,
        ),
        title: Text('${item.sortOrder}. ${item.stem}',
            maxLines: 2, overflow: TextOverflow.ellipsis, style: theme.textTheme.bodyMedium),
        subtitle: Text(item.topicName, style: theme.textTheme.bodySmall),
        childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        expandedCrossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(item.stem, style: theme.textTheme.bodyMedium),
          const SizedBox(height: 12),
          for (final option in item.options)
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(
                    option.id == item.correctOptionId
                        ? Icons.check
                        : option.id == item.selectedOptionId
                            ? Icons.close
                            : Icons.circle_outlined,
                    size: 16,
                    color: option.id == item.correctOptionId
                        ? Colors.green.shade600
                        : option.id == item.selectedOptionId
                            ? theme.colorScheme.error
                            : theme.colorScheme.outline,
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '${option.label}) ${option.text}',
                      style: theme.textTheme.bodySmall?.copyWith(
                        fontWeight:
                            option.id == item.correctOptionId ? FontWeight.w700 : FontWeight.w400,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          if (item.selectedOptionId == null)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text('Javob berilmagan',
                  style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.error)),
            ),
          if (item.explanation != null) ...[
            const SizedBox(height: 10),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: theme.colorScheme.surfaceContainerHighest,
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text(item.explanation!, style: theme.textTheme.bodySmall),
            ),
          ],
        ],
      ),
    );
  }
}
