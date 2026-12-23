"""Deterministic generated-output checks; no networking or model calls."""
from fractions import Fraction
import json
import random
import sys

from quality import raw_verdict


def stress():
    randomizer = random.Random(71207)
    count = 0

    def case(raw, key, expected):
        nonlocal count
        actual = raw_verdict(raw, key)
        if actual != expected:
            raise AssertionError(f'case {count}: expected {expected}, got {actual}')
        count += 1

    for n in range(300):
        a, b = randomizer.randint(-100000, 100000), randomizer.randint(1, 100000)
        answer = Fraction(a, b) + 1
        key = [{'kind':'arithmetic','operation':'add','operands':[f'{a}/{b}', '1']}]
        case(f'{answer.numerator}/{answer.denominator}', key, 'pass')
        k = randomizer.randint(2, 30)
        case(f'{k * answer.numerator}/{k * answer.denominator}', key, 'format_error')
        other = answer + 1
        case(f'{other.numerator}/{other.denominator}', key, 'wrong_value')
        identifier = f'{n:06d}'
        raw = json.dumps({'id': identifier, 'notes': [f'परीक्षण {n}', None], 'approved': False},
                         ensure_ascii=False)
        key = [{'kind':'exact','expected':{'id':identifier,'approved':False,'notes':[f'परीक्षण {n}',None]}}]
        case(raw, key, 'pass')
        case(raw.replace('false', '0'), key, 'wrong_value')
        case(raw.replace('"approved": false', '"approved": true, "approved": false'), key, 'format_error')
        case(raw + '\nDone', key, 'format_error')

    # A byte ceiling must be a byte ceiling, not a character count.
    for value, char in (('ascii', 'a'), ('unicode', 'é')):
        size = 65534 // len(char.encode())
        raw = '"' + char * size + '"'
        key = [{'kind':'exact','expected':char * size}]
        case(raw, key, 'pass')
        case(raw + ' ', key, 'invalid_raw_output')

    return {'python': sys.version.split()[0], 'passed': count, 'seed': 71207, 'model_calls': 0}


if __name__ == '__main__':
    print(json.dumps(stress(), indent=2))
