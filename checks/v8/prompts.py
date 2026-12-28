"""The 50 fixed prompts of V8. Written for this check; nothing in them comes from the user or from logs.

  8 completions of fewer than 24 tokens, which take another path through the engine       8 with tools offered
  14 questions in prose and 14 about code, in the chat format                             3 of 1,000 and 3 of 3,000 numbered lines
The long ones are made by arithmetic, so that they are the same everywhere and each line differs. LOGGED also ask for log probabilities.
"""
SHORT = ['The capital of France is', 'def fibonacci(n):\n', '1, 2, 3, 5, 8, 13,', 'Once upon a time', 'Water boils at', 'SELECT name FROM', 'In the year 1969', 'The three laws of motion']
PROSE = ['Explain in four paragraphs why the sky is blue and sunsets are red.', 'Compare the causes of the First and the Second World War.',
         'Write a short story about a lighthouse keeper who finds a letter.', 'Describe how a refrigerator moves heat from cold to warm.',
         'What are the arguments for and against a four-day work week?', 'Give a recipe for vegetable soup for six people, with quantities.',
         'Explain compound interest to a twelve year old, with one worked example.', 'Summarise the life cycle of a star of the mass of the sun.',
         'Schreibe einen kurzen Brief, in dem du dich fuer ein Geschenk bedankst.', 'Explique la difference entre meteo et climat en francais.',
         'List ten uses of a brick that have nothing to do with building.', 'How did the printing press change Europe?',
         'A train leaves at 09:40 and drives 210 km at 84 km/h. When does it arrive? Show the steps.', 'Write a sonnet about a broken clock.']
CODE = ['Write a C function that reverses a singly linked list in place. Explain each line.', 'Write a Python class for an LRU cache without functools.',
        'Find the error: for (unsigned i = 10; i >= 0; i--) puts("x"); and explain it.', 'Write a SQL query for the second highest salary per department.',
        'Implement binary search in Rust and state its invariants.', 'Explain what a memory barrier is, with an example in C++.',
        'Write a bash script that lists the ten largest files under a folder.', 'Translate this to JavaScript: [x*x for x in range(10) if x % 3]',
        'Write a regular expression for ISO 8601 dates and explain its parts.', 'Implement quicksort in Haskell and discuss its cost.',
        'Write a Makefile for a project with two C files and one header.', 'Explain the difference between a mutex and a semaphore with code.',
        'Write a unit test in pytest for a function that parses "key=value" lines.', 'Implement matrix multiplication in C with loop blocking.']
ASK = ['What is the weather in Oslo tomorrow?', 'Add a meeting with Ana on Friday at 15:00.', 'What is 17.5 percent of 2,480?', 'Search for flights from Rome to Lisbon on 3 May.',
       'What is the weather in Lima, and in Quito?', 'Remind me to water the plants at 18:30.', 'Convert 250 US dollars to euros.', 'What time is it in Tokyo?']
TOOLS = [{'type': 'function', 'function': {'name': n, 'description': d, 'parameters': {'type': 'object', 'properties': {p: {'type': 'string'} for p in ps}, 'required': ps}}}
         for n, d, ps in (('get_weather', 'Weather for a city and a day', ['city', 'day']), ('add_event', 'Add an event to the calendar', ['title', 'when']),
                          ('calculate', 'Evaluate an arithmetic expression', ['expression']), ('search_flights', 'Find flights', ['origin', 'destination', 'date']),
                          ('convert_currency', 'Convert an amount', ['amount', 'source', 'target']), ('current_time', 'The time in a city', ['city']))]
END = ('How many lines hold the word "copper"? Then name the first five of them.', 'Write a summary of what this log shows, and say which unit has the highest mean.',
       'Which line numbers divisible by 97 hold the word "salt"?')
WORDS = 'copper salt river lamp stone wheat glass iron cedar wool paper amber'.split()


def log(lines, seed):
    out, x = [], seed
    for i in range(1, lines + 1):
        x = (x * 1103515245 + 12345) % 2 ** 31
        out.append(f'{i:05} unit {x // 7 % 41} {WORDS[x // 65536 % 12]} {WORDS[x // 1024 % 12]} {x % 1000 / 10}')
    return '\n'.join(out)


def requests(model, tokens=512):
    """[(name, path, body)] in a fixed order."""
    same = {'model': model, 'max_tokens': tokens, 'temperature': 0, 'ignore_eos': True}
    chat = lambda text, **kw: ('/v1/chat/completions', {**same, 'messages': [{'role': 'user', 'content': text}], **kw})
    out = [(f'short{i}', '/v1/completions', {**same, 'prompt': t}) for i, t in enumerate(SHORT)]
    out += [(f'prose{i}', *chat(t)) for i, t in enumerate(PROSE)] + [(f'code{i}', *chat(t)) for i, t in enumerate(CODE)]
    out += [(f'tool{i}', *chat(t, tools=TOOLS)) for i, t in enumerate(ASK)]
    out += [(f'long{n}_{i}', *chat(log(n, 7 * n + i) + '\n\n' + q)) for n in (1000, 3000) for i, q in enumerate(END)]
    for name, path, body in out:
        if name in ('prose0', 'code0', 'tool0', 'long1000_0'):
            body.update(logprobs=True, top_logprobs=5)
    assert len(out) == len({n for n, _, _ in out}) == 50
    return out
