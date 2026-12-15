"""Benchmark data. Ambiguity sets are hand-written (frozen before the first run). Compression and cache sets are generated with a fixed seed."""
import random

AMBIGUOUS = [
    "Fix it.", "Make this better.", "Write something for the website.", "Help me with my essay.",
    "Do the thing we talked about yesterday.", "Summarize the document.", "Review my code and make it good.",
    "Write a short but very detailed report on climate.", "Translate this into the right language.", "Plan the trip.",
    "Give me some ideas for a few products that are cool.", "What do you think about it?",
    "Rewrite the email so it's more professional but also casual and fun.", "Explain the KRZ protocol.",
    "Optimize the query.", "Write a function that processes the data and returns the result.", "Create a logo.",
    "Update the report and send it to them, then also fix the formatting, then translate it, then post it online, and notify everyone.",
    "I need help.", "Make the app faster.", "Compare them.", "Draft a proposal.",
    "Write a long article about it but keep it under 100 words.", "Clean up the file.",
]

CLEAR = [
    "Convert 5 miles to kilometers.",
    "Summarize the following text in exactly 3 bullet points for a high-school student.\n\n```\nThe mitochondria is the organelle that produces most of the cell's ATP through oxidative phosphorylation.\n```",
    "Write a Python function is_prime(n) that returns True for prime integers n >= 2 and False otherwise. Include 3 pytest tests.",
    "Hi! Hope you're well. Could you please translate 'Where is the train station?' into French? Thanks so much!",
    "You are a senior tax accountant. Explain the difference between a Roth and a traditional IRA to a 25-year-old in under 150 words.",
    "List the five largest countries by area, as a markdown table with columns country and area in km2.",
    "What is the capital of Australia?",
    "Fix the off-by-one error in this loop:\n```python\nfor i in range(1, len(xs)):\n    total += xs[i]\n```",
    "Write a haiku about autumn rain.",
    "Draft a 2-sentence apology email to a customer whose order #4471 arrived 3 days late.",
    "Explain how HTTPS works to a beginner in 200 words or fewer.",
    "Compare PostgreSQL and MySQL for a small e-commerce site with 10k products, in a table with 4 criteria.",
    "Generate 10 name ideas for a coffee shop in Minneapolis; return as a numbered list.",
    "Rewrite this sentence in the passive voice: 'The committee approved the budget.'",
    "Calculate the compound interest on $2,000 at 5% annual rate over 3 years.",
    "Describe the plot of Hamlet in three sentences.",
    "Write a SQL query that returns the top 5 customers by total order value from tables customers(id, name) and orders(id, customer_id, total).",
    "Please summarize the article below in one paragraph.\n\nArticle: The city council voted 7-2 on Tuesday to extend the bike lane network by 12 miles by 2028, citing a 20 percent rise in cyclist injuries.",
    "Translate to Spanish: 'The meeting is moved to Friday at 3 pm.'",
    "Give me a 7-day beginner running plan, 20 minutes per day, as a table.",
    "What are the main causes of the French Revolution? Answer in 5 bullet points.",
    "Write a regex that matches US ZIP codes, both 5-digit and ZIP+4.",
    "Create a Python class Stack with push, pop, and peek methods and type hints.",
    "Suggest three titles for a blog post about composting in apartments, each under 8 words.",
]

_FILLER_OPEN = ["Hi there! ", "Hello, I hope you are doing well. ", "Hey, quick one. ", "Good morning! ", ""]
_FILLER_ASK = ["Could you please ", "Can you possibly ", "I was wondering if you could ", "I would like you to ", "I need you to ", ""]
_FILLER_CLOSE = [" Thanks so much in advance!", " Thank you!", " I really appreciate it.", "", " Please just make sure it is basically perfect."]

_TASKS = [
    ("summarize", "the {doc} for {aud} in {n} bullet points", ["doc", "aud", "n"]),
    ("write", "a {n}-line {doc} for {aud}", ["doc", "aud", "n"]),
    ("explain", "the {doc} to {aud} using {n} examples", ["doc", "aud", "n"]),
]
_DOC = ["Q3 sales memo", "privacy policy", "incident report", "grant proposal", "release notes"]
_AUD = ["the CFO", "new hires", "the board", "high-school students", "support agents"]
_TABOO = ["speculation about layoffs", "competitor names", "personal data", "legal advice", "unverified numbers"]
_FMT = ["JSON", "markdown", "plain text", "YAML"]
_N = ["3", "4", "5", "6"]


def compression_set(n=30, seed=11):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        verb, body, slots = rng.choice(_TASKS)
        v = {"doc": rng.choice(_DOC), "aud": rng.choice(_AUD), "n": rng.choice(_N)}
        taboo, fmt = rng.choice(_TABOO), rng.choice(_FMT)
        task = verb.capitalize() + " " + body.format(**v) + "."
        rules = ["Never include %s." % taboo, "Respond in %s." % fmt]
        text = (rng.choice(_FILLER_OPEN) + rng.choice(_FILLER_ASK) + task[0].lower() + task[1:]).rstrip(".") + ". " + " ".join(rules) + rng.choice(_FILLER_CLOSE)
        if rng.random() < 0.4:
            text += " " + rules[0]               # a repeated instruction, as people do
        keep = [v["doc"], v["aud"], v["n"], taboo, fmt, "never"]
        out.append({"text": text, "must_keep": keep})
    return out


_CACHE_ROLES = ["You are a careful financial analyst.", "You are a careful financial analyst!", "you are a careful financial analyst."]
_CACHE_RULES = [
    "Never invent figures.", "Cite the section number for every claim.", "Use plain language.", "Do not give legal advice.",
    "Flag any number you could not verify.", "Keep each bullet under 25 words.",
]
_CACHE_FMT = ["Respond in markdown.", "Respond in markdown!"]


def cache_stream(templates=8, variants=6, seed=5):
    """Same intent, different surface form: rule order, punctuation, filler, bullets. Per-request data differs. Interleaved."""
    rng = random.Random(seed)
    reqs = []
    for t in range(templates):
        rules = rng.sample(_CACHE_RULES, 5)
        for v in range(variants):
            order = rules[:]
            rng.shuffle(order)
            bullet = rng.choice(["", "- ", "* "])
            sep = rng.choice([" ", "\n"])
            body = sep.join(bullet + r[:-1] + rng.choice([".", ".", "!"]) for r in order)
            data = "Report %d-%d: revenue %d, costs %d." % (t, v, rng.randint(100, 900), rng.randint(50, 500))
            text = "%s%s %s%s %s Summarize the report below.\n\n%s" % (
                rng.choice(_FILLER_OPEN), rng.choice(_CACHE_ROLES), body, sep, rng.choice(_CACHE_FMT), data)
            reqs.append((t, text))
    rng.shuffle(reqs)
    return [r for _, r in reqs]


# Hold-out set, written AFTER the first run and BEFORE any rule was changed. Never used to tune a rule.
AMBIGUOUS_HOLDOUT = [
    "Rewrite it.", "Can you look at my resume?", "Write a speech.", "Tell me about the project.", "Make the presentation more engaging.",
    "Generate a report from the numbers.", "Fix the bug.", "What's the best option?",
    "Write a catchy slogan and a detailed 5000-word whitepaper in one sentence.", "Teach me about the topic.", "Improve the design.",
    "Convert the file to the right format.", "Summarize this.", "Explain it simply but include every technical detail.",
    "Write an email to the client.", "Do what I asked earlier.", "Name the thing.", "Is this good?", "Build me an app.",
    "Check the numbers and send them over.",
]
CLEAR_HOLDOUT = [
    "Translate 'good morning' into German.",
    "Write a bash one-liner that counts lines in all .py files under ./src.",
    "Summarize the paragraph below in one sentence.\n\nParagraph: The company reported revenue of $4.2 million in Q2, up 8 percent year over year, driven by subscription growth.",
    "List three differences between TCP and UDP in a bullet list.",
    "What year did the Berlin Wall fall?",
    "Write a limerick about a cat who loves lasagna.",
    "Explain recursion to a 10-year-old using a Russian-doll analogy, in under 120 words.",
    "Create a JSON schema for a user with fields id (integer), email (string), and created_at (ISO date).",
    "Rewrite the following in a friendly tone: 'Your payment is overdue.'",
    "Give me a 3-course vegetarian dinner menu for 6 people, with prep times.",
    "Fix the syntax error in: print('hello'",
    "Calculate the area of a circle with radius 7 cm.",
    "Draft a LinkedIn post announcing our new office in Austin, 60 words maximum.",
    "Compare Kubernetes and Docker Swarm for a 5-person startup, in a table with cost, learning curve, and scaling.",
    "Write unit tests for a function add(a, b) that returns the sum, using pytest.",
    "What is the difference between affect and effect? Give one example sentence for each.",
    "Outline a 5-paragraph essay on the causes of World War I.",
    "Hello! Could you kindly convert 72 Fahrenheit to Celsius? Thank you very much!",
    "Suggest 4 icebreaker questions for a remote team meeting of 12 people.",
    "Write a Python script that downloads https://example.com and prints the HTTP status code.",
]


# Set 3: written AFTER the rule fixes, run ONCE, never used to tune anything. The only unbiased ambiguity number.
AMBIGUOUS_3 = [
    "Make my website pop.", "Shorten the intro.", "Proofread.", "Give me feedback on my plan.", "Turn it into a table.",
    "Write a poem that is both extremely long and very brief.", "Sort out the budget.", "Prepare the slides for tomorrow's thing.",
    "Tell me how to do it.", "Respond to the complaint.", "Find the best one.", "What does the FNQ metric mean?",
    "Write code.", "Combine them into one.", "Analyze the results.", "Brainstorm some stuff for the launch.",
    "Do the usual.", "Rewrite my cover letter to sound better.", "Update the docs and then redo the diagrams and rename the modules and fix the tests and tag a release.",
    "Is it safe?",
]
CLEAR_3 = [
    "Write a Python function that reverses a string without using slicing.",
    "Give me the boiling point of ethanol in Celsius.",
    "Summarize the text below in two sentences.\n\nText: Honeybee colonies decline in winter because foragers stop flying below 10 degrees Celsius, so workers cluster to keep the queen warm.",
    "Create a weekly meal-prep plan for one person, vegetarian, 1800 calories per day, as a table.",
    "List the planets of the solar system in order from the sun.",
    "Explain what a hash table is to a first-year student in about 100 words.",
    "Write a cover letter opening paragraph for a junior data analyst role at a logistics company, in a confident tone, 70 words max.",
    "Translate the following into Italian: 'Please confirm your reservation by Monday.'",
    "What is 17 percent of 2,400?",
    "Draft three subject lines for a newsletter about urban beekeeping, each under 50 characters.",
    "Write a JavaScript function debounce(fn, ms) that delays calling fn until ms milliseconds after the last call.",
    "Compare electric and gas stoves for a family of four, covering cost, safety, and cooking performance, in a short table.",
    "Describe how photosynthesis works in 4 numbered steps.",
    "Convert this CSV row to JSON: name=Ana, age=31, city=Lisbon.",
    "Suggest five weekend activities in Chicago for two adults who like museums and jazz.",
    "Explain the Monty Hall problem and why switching doubles the win probability.",
    "Write a git command that undoes the last commit but keeps the changes staged.",
    "Outline a 10-minute talk on remote-work burnout with three main points and a closing call to action.",
    "Thanks in advance! Could you please rewrite 'We regret to inform you' as a warmer sentence, keeping it under 15 words?",
    "Generate 6 multiple-choice quiz questions about the water cycle for 5th graders, with answers marked.",
]
