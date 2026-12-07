import json
import time
from pathlib import Path
from collections import Counter
from gemini import analyze_feedback


def evaluate():
    path = Path(__file__).parent
    with open(path / 'test_cases.json', encoding='utf-8') as file:
        cases = json.load(file)
    with open(path / 'priorities.json', encoding='utf-8') as file:
        levels = list(json.load(file))

    totals = Counter()
    correct = Counter()
    errors = 0
    critical_misses = 0
    results = []

    for i, case in enumerate(cases, 1):
        expected = case['expected_priority']
        totals[expected] += 1
        try:
            result = analyze_feedback(case['issue_type'], case['description'])
            predicted = result['priority']
            if predicted not in levels:
                raise ValueError('Invalid priority')
            matched = predicted == expected
            correct[expected] += int(matched)
            if expected == 'critical' and not matched:
                critical_misses += 1
            status = 'PASS' if matched else 'FAIL'
            results.append({**case, 'predicted_priority': predicted, 'correct': matched})
            print(f'{i}. {status}: expected {expected}, got {predicted}')
        except Exception as error:
            errors += 1
            results.append({**case, 'error': type(error).__name__})
            print(f"{i}. ERROR: {type(error).__name__}: {error}")
        finally:
            time.sleep(5)

    total = len(cases)
    print('\nResults')
    for level in levels:
        print(f'{level}: {correct[level]}/{totals[level]}')
    print(f'Overall accuracy: {sum(correct.values()) / total:.1%}')
    print(f'API or validation errors: {errors}')
    print(f'Critical cases misclassified: {critical_misses}')
    with open(path / 'evaluation_results.json', 'w', encoding='utf-8') as file:
        json.dump(results, file, indent=4)


if __name__ == '__main__':
    evaluate()
