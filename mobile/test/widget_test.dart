import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:tayyor/models/models.dart';
import 'package:tayyor/screens/result_screen.dart';
import 'package:tayyor/widgets/common.dart';

/// Widget-level smoke tests for the two screens a student actually reads: the
/// result, and the offline messaging that tells them their work is safe.
void main() {
  Widget wrap(Widget child) => MaterialApp(home: child);

  group('verdict presentation', () {
    testWidgets('a borderline result is not dressed up as a pass', (tester) async {
      await tester.pumpWidget(wrap(ResultScreen(result: _result(verdict: 'borderline'))));

      expect(find.text('CHEGARADA'), findsOneWidget);
      expect(find.text('TAYYOR'), findsNothing);
    });

    testWidgets('a ready result shows the score against the pass mark', (tester) async {
      await tester.pumpWidget(wrap(ResultScreen(result: _result(
        verdict: 'ready',
        rawPoints: 30.8,
        percent: 93.3,
      ))));

      expect(find.text('TAYYOR'), findsOneWidget);
      // The pass mark has to be on screen: a bare score does not tell a
      // student whether they would have passed.
      expect(find.textContaining('11.87'), findsWidgets);
    });

    testWidgets('a not-ready result names the topics to drill', (tester) async {
      await tester.pumpWidget(wrap(ResultScreen(result: _result(verdict: 'not_ready'))));

      expect(find.text('TAYYOR EMAS'), findsOneWidget);
      expect(find.text('Mustaqillik davri'), findsOneWidget);
      expect(find.text('Avval shu mavzularni mustahkamlang'), findsOneWidget);
    });

    testWidgets('an over-time paper is flagged', (tester) async {
      await tester.pumpWidget(wrap(ResultScreen(result: _result(status: 'expired'))));
      expect(find.textContaining('kech yakunlandi'), findsOneWidget);
    });

    testWidgets('the predicted score is shown, not just this paper', (tester) async {
      await tester.pumpWidget(wrap(ResultScreen(result: _result(predictedPoints: 19.5))));
      expect(find.text('Prognoz'), findsOneWidget);
      expect(find.textContaining('19.5'), findsWidgets);
    });
  });

  group('verdict badge', () {
    for (final entry in {
      Verdict.ready: 'TAYYOR',
      Verdict.borderline: 'CHEGARADA',
      Verdict.notReady: 'TAYYOR EMAS',
    }.entries) {
      testWidgets('renders ${entry.value}', (tester) async {
        await tester.pumpWidget(wrap(Scaffold(body: VerdictBadge(verdict: entry.key))));
        expect(find.text(entry.value), findsOneWidget);
      });
    }

    testWidgets('borderline and ready do not share a colour', (tester) async {
      await tester.pumpWidget(wrap(const Scaffold(
        body: Column(children: [
          VerdictBadge(verdict: Verdict.ready),
          VerdictBadge(verdict: Verdict.borderline),
        ]),
      )));

      final colours = tester
          .widgetList<Container>(find.descendant(
            of: find.byType(VerdictBadge),
            matching: find.byType(Container),
          ))
          .map((c) => (c.decoration as BoxDecoration).color)
          .toList();

      expect(colours, hasLength(2));
      expect(colours[0], isNot(colours[1]));
    });
  });

  group('offline messaging', () {
    testWidgets('the banner says the exam can continue', (tester) async {
      await tester.pumpWidget(wrap(const Scaffold(body: OfflineBanner())));
      expect(find.textContaining('Oflayn'), findsOneWidget);
      expect(find.byIcon(Icons.cloud_off_outlined), findsOneWidget);
    });
  });

  group('formatting', () {
    test('scores drop trailing zeros the way DTM quotes them', () {
      expect(fmt(33.00), '33');
      expect(fmt(1.10), '1.1');
      expect(fmt(23.10), '23.1');
      expect(fmt(11.87), '11.87');
      expect(fmt(0.0), '0');
    });

    test('soʻm amounts are grouped for readability', () {
      expect(formatSum(19000), '19 000 soʻm');
      expect(formatSum(556200), '556 200 soʻm');
      expect(formatSum(900), '900 soʻm');
    });
  });
}

AttemptResult _result({
  String verdict = 'borderline',
  String status = 'submitted',
  double rawPoints = 11.0,
  double percent = 33.3,
  double predictedPoints = 11.0,
}) {
  return AttemptResult(
    attemptId: 1,
    templateTitle: 'DTM — majburiy blok',
    status: status,
    rawPoints: rawPoints,
    maxPoints: 33.0,
    percent: percent,
    passPoints: 11.87,
    correctCount: 10,
    questionCount: 30,
    answeredCount: 30,
    predictedPoints: predictedPoints,
    verdict: verdictFromString(verdict),
    verdictMessage: 'Test uchun xabar.',
    bySubject: const [
      Breakdown(
        key: 'matematika',
        name: 'Matematika',
        total: 10,
        correct: 6,
        pointsEarned: 6.6,
        pointsPossible: 11.0,
        percent: 60.0,
      ),
    ],
    byTopic: const [],
    weakestTopics: const [
      Breakdown(
        key: 'tarix.mustaqillik',
        name: 'Mustaqillik davri',
        total: 4,
        correct: 0,
        pointsEarned: 0.0,
        pointsPossible: 4.4,
        percent: 0.0,
      ),
    ],
    review: const [],
  );
}
