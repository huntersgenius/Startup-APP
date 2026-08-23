import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:tayyor/models/models.dart';
import 'package:tayyor/services/offline_store.dart';

/// These tests cover the promise the product makes to a student in a district
/// with unreliable 4G: start a paper, lose signal, keep answering, and lose
/// nothing.
void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  Attempt buildAttempt({int id = 1}) => Attempt(
        id: id,
        templateId: 1,
        templateTitle: 'DTM — majburiy blok',
        status: 'in_progress',
        startedAt: DateTime.utc(2026, 8, 20, 9),
        deadlineAt: DateTime.utc(2026, 8, 20, 9, 45),
        maxPoints: 33.0,
        passPoints: 23.1,
        items: [
          for (var i = 1; i <= 3; i++)
            AttemptItem(
              sortOrder: i,
              questionId: 100 + i,
              subjectCode: 'matematika',
              topicName: 'Algebra',
              points: 1.1,
              stem: 'Savol $i — Oʻzbek tilida, gʻ va oʻ harflari bilan',
              options: [
                AnswerOption(id: i * 10 + 1, label: 'A', text: 'Birinchi'),
                AnswerOption(id: i * 10 + 2, label: 'B', text: 'Ikkinchi'),
              ],
            ),
        ],
      );

  test('a downloaded paper survives a cold start intact', () async {
    final store = OfflineStore();
    await store.writeAttempt(buildAttempt());

    // A brand-new store instance stands in for the app being killed and
    // relaunched mid-exam.
    final restored = await OfflineStore().readAttempt();

    expect(restored, isNotNull);
    expect(restored!.id, 1);
    expect(restored.items, hasLength(3));
    expect(restored.deadlineAt.toUtc(), DateTime.utc(2026, 8, 20, 9, 45));
    // Uzbek Latin apostrophes must round-trip through storage untouched.
    expect(restored.items.first.stem, contains('gʻ'));
    expect(restored.items.first.options.first.label, 'A');
  });

  test('answers persist across a restart', () async {
    final store = OfflineStore();
    await store.writeAttempt(buildAttempt());
    await store.writeAnswers({1: 11, 2: null, 3: 32});

    final restored = await OfflineStore().readAnswers();
    expect(restored[1], 11);
    // An explicit blank is a recorded decision, not a missing key.
    expect(restored.containsKey(2), isTrue);
    expect(restored[2], isNull);
    expect(restored[3], 32);
  });

  test('the submission key is minted once and never changes for a paper', () async {
    final store = OfflineStore();
    await store.writeAttempt(buildAttempt());

    final first = await store.readSubmissionKey();
    final second = await store.readSubmissionKey();
    final afterRestart = await OfflineStore().readSubmissionKey();

    // This stability is exactly what makes retrying an interrupted upload safe:
    // the server sees the same submission, not a second one.
    expect(second, first);
    expect(afterRestart, first);
    expect(first, hasLength(32));
  });

  test('a new paper gets a fresh key and no leftover answers', () async {
    final store = OfflineStore();
    await store.writeAttempt(buildAttempt(id: 1));
    await store.writeAnswers({1: 11});
    final firstKey = await store.readSubmissionKey();

    await store.writeAttempt(buildAttempt(id: 2));

    expect(await store.readSubmissionKey(), isNot(firstKey));
    expect(await store.readAnswers(), isEmpty);
  });

  test('a finished-but-unsent paper is flagged for automatic retry', () async {
    final store = OfflineStore();
    await store.writeAttempt(buildAttempt());
    expect(await store.hasPendingUpload(), isFalse);

    await store.markPendingUpload();

    expect(await OfflineStore().hasPendingUpload(), isTrue);
  });

  test('clearing an attempt leaves no trace for the next one', () async {
    final store = OfflineStore();
    await store.writeAttempt(buildAttempt());
    await store.writeAnswers({1: 11});
    await store.markPendingUpload();

    await store.clearAttempt();

    expect(await store.readAttempt(), isNull);
    expect(await store.readAnswers(), isEmpty);
    expect(await store.hasPendingUpload(), isFalse);
  });

  test('signing out drops the session and any paper in progress', () async {
    final store = OfflineStore();
    await store.writeSession(
      'token-abc',
      const User(id: 1, phone: '+998901112233', locale: 'uz', mockCredits: 3),
    );
    await store.writeAttempt(buildAttempt());

    await store.clearSession();

    expect(await store.readToken(), isNull);
    expect(await store.readUser(), isNull);
    expect(await store.readAttempt(), isNull);
  });

  test('a cached user is restored for an offline cold start', () async {
    final store = OfflineStore();
    await store.writeSession(
      'token-abc',
      const User(id: 7, phone: '+998907654321', displayName: 'Aziz', locale: 'ru', mockCredits: 5),
    );

    final restored = await OfflineStore().readUser();
    expect(restored!.id, 7);
    expect(restored.displayName, 'Aziz');
    expect(restored.locale, 'ru');
    expect(restored.mockCredits, 5);
  });

  test('locale defaults to Uzbek', () async {
    expect(await OfflineStore().readLocale(), 'uz');
    await OfflineStore().writeLocale('ru');
    expect(await OfflineStore().readLocale(), 'ru');
  });
}
