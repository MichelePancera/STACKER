<!--
Draft v1 (22 Dec 2026) of a case study on STACKER for stack-assessment.org, at Chris Sangwin's request.
Not published. To be published only once signed, up-to-date installers for Windows and Mac are out.
Format: IDEMS's STACK case studies (e.g. Georg Osang, "Translating STACK questions with AI using DeepL", 2025).
Marks: [TO CONFIRM] = fact to check; [FIGURE n] = image to prepare; [VIDEO] = video to embed (the ~5-minute version).
Sources: the IJMEST Classroom Note draft (Approach 2), the 30 Sep 2026 case-study draft, this README.
-->

# STACKER: AI assistants for writing STACK questions and keeping question banks

Michele Pancera, IDEMS International [TO CONFIRM: co-authors]

## Abstract

STACKER is a desktop application for managing banks of STACK questions and for writing, testing and improving them, alone or with colleagues. AI assistants help at every step, but the person decides: what a question asks, how it marks, what feedback it gives, and what goes into the bank. Whatever a program can check is checked by a program, through STACK's own engine, before a person sees the question. This case study describes how STACKER works, what it has been used for so far (about 920 questions for university courses in Italy and secondary textbooks in Niger and South Sudan), what it costs, and what we have not solved yet. STACKER is free and open source (GPL-3.0); installers for Windows and Mac are available [TO CONFIRM: signed installers, link].

[VIDEO: the 5-minute STACKER video, if ready; otherwise the 90-second one]

## Motivation

STACK can give every student their own version of a question, mark the answer with a computer algebra system and respond to the particular mistake the student made. Writing a question that does all of this well is the hard part. It takes hours, sometimes days, of expert work: the random variants, the potential response trees, the feedback for each likely mistake, and the tests that show the question behaves. Keeping a bank of such questions working over the years takes more.

AI can take over much of this work. It should not take over the decisions. A lecturer who knows the course knows which mistakes matter, which variants are fair and what feedback helps. The aim of STACKER is to bring those choices forward and to automate the rest.

I started with a single assistant, a custom GPT we called Baby STACK, which drafted a question's Maxima code, text and feedback for the author to paste into Moodle. It showed that a model can draft the parts of a STACK question. It also showed what was missing: nothing checked the draft before it reached Moodle, errors came out one at a time, and the work lived in a chat, with no tests and no history. STACKER keeps the idea and adds those parts.

The closest recent work is Ben Davies and Adam Clearwater's [SMP A-level textbook built in STACK with AI agents](https://stack-assessment.org/CaseStudies/2026/SMP_Textbook/). In their workflow, supervised agents in a coding assistant turn a textbook into a STACK course. STACKER takes a different route to a similar goal: an application in which the program holds the sequence of steps and gives the AI one step at a time, built for a lecturer or a team who write and maintain question banks. The two are complementary, and we have learned from each other. A Classroom Note comparing the two approaches is in preparation for IJMEST [TO CONFIRM: wording agreed with co-authors and editors].

## Technical execution

### A bank, not a single question

In STACKER, questions live in a bank. A bank is a git repository, so every version is kept, drafts stay apart until someone adds them, and colleagues split the work through issues. Nobody needs to know git to use it. A bank holds ordinary, complete STACK XML, which Moodle imports with or without STACKER, and it can be kept in sync with Moodle in both directions through the `qbank_gitsync` plugin. Questions can be grouped into quizzes, and a batch can plan and build several questions together, if wished from documents such as lecture notes or a textbook chapter.

The AI is optional. Browsing a bank, trying a question as a student, editing it by hand in a form laid out like Moodle's, checking it with STACK and downloading it for Moodle all work without an AI and cost nothing.

### How a question is made

The lecturer describes the question in their own words. Then:

1. **Starting from what exists.** The Planner looks for similar questions in the lecturer's banks and in an open bank that began with STACK's own question library, and shows them as cards with a preview. The lecturer can start from one, take one as it is, or start afresh.
2. **The plan.** This is where the lecturer's main input lies. The Planner and the lecturer agree what the question is for, its parts, what varies between students, how each answer is judged and, for each part, the one or two mistakes students make most often, each with its own feedback. Everything after this rests on the plan.
3. **Writing and testing.** An assistant writes the question from the plan, and a program checks it. Known faults are refused before anything runs. STACK's engine runs the question on several random versions, and the program tries answers nobody wrote down: the right answer expanded, factorised or simplified, near misses, a letter where a number belongs, and each planned mistake, which must reach its own feedback. What fails goes back to the author assistant to be fixed.
4. **Students, simulated.** Two more assistants try the question as a student sees it, without seeing how it is built. One tries to answer it, in different ways; the other tries to break it.
5. **Review.** The lecturer reviews the question with the Planner, previews it, can see or edit its code, and approves it or asks for changes. Nothing reaches the bank without the lecturer's button.

[FIGURE 1: the plan agreed with the Planner, next to the preview]
[FIGURE 2: the review screen, with the results of the checks and the simulated students]

### What code can check is not left to the AI

This is the idea that shapes the rest. Every check a program can do raises the questions' quality, speeds the work up and lowers how much the AI itself has to get right. That last point matters for cost: the more the program checks, the smaller and cheaper the models that can do the work. STACKER's own code is covered by more than 3,500 automated tests.

### Not tied to one AI company

Each assistant can use its own model, from several providers: Anthropic, OpenAI, xAI, DeepSeek, models reached through OpenRouter, and open models run on one's own server or computer. The cost of every run is recorded and shown. A lecturer who already pays for Claude Code can also use STACKER from inside it, with the subscription doing the AI's work while STACKER's program still runs every step and check, but without the application's interface.

### Safe by design, and open to change

A model can only return text or call the few tools its step allows: it cannot run commands or read files on the lecturer's computer, and the assistants never touch Moodle. Almost everything else is open to change inside the application: the assistants' instructions, the reference pages they read, the rules, the code of many checks, and the sequence of steps itself. A department's notation, say, can become a rule for one bank that every assistant then follows.

When an assistant meets a fault, or a lesson its instructions lack, it can report it to the project and propose a small fix, which a maintainer reviews. Reports are public and contain nothing from the person's banks. This can be turned off.

## Results

**Questions written.** STACKER and the same tools used through a coding assistant have produced about 920 questions so far [TO CONFIRM: total and split]:

- **University of Trieste**: 91 questions, continuing the work described in the [2024 Trieste case study](https://stack-assessment.org/CaseStudies/2024/Integrating_STACK_at_the_University_of_Trieste_Italy/), with Danilo Lewański. In a review of 32 questions of a linear algebra batch, every question validated against the STACK API and imported cleanly, and the 51 mark-losing branches of the potential response trees that gave the student no feedback (across 15 questions) now each carry a message. Five questions that could not be tested at all became testable, and the proof questions moved from all-or-nothing marking to partial credit. [TO CONFIRM: these figures are from September; update if the review went further]
- **Niger and South Sudan**: 571 and 241 questions for secondary-school mathematics textbooks, written by directing Claude Code with STACKER's checks [TO CONFIRM: who did what]. Across more than 12,000 question tests, no branch takes marks away without telling the student why. These textbooks are new: the questions are not yet used in class.
- **Other banks**: questions for the Additional Mathematics textbook in Ghana and a smaller set for [TO CONFIRM: SRM, 21 questions].

**Use outside IDEMS.** At Maseno University and INNODEMS in Kenya, STACKER is being used [TO CONFIRM: by whom, since when, how much], including to connect questions to interactive PreTeXt textbooks.

**Cost.** Measured in November 2026, one question from plan to first review, with the checks and the two simulated students, cost about 3 to 5 US cents with every assistant on a small model (Claude Haiku 5.5), and about 28 cents with a larger one (Claude Sonnet 5.5) as Planner and author. Only three questions were measured, and fixing a question after review adds to the cost, so these are orders of magnitude. For comparison, a question written by hand takes hours of expert time.

**What these numbers do not show.** They are measures of the questions: whether they validate, whether every mistake reaches feedback, whether the tests pass. They are not measures of whether students learn more. That is the question we want to address next.

## Challenges

**Small models need more design, not fewer errors.** A large model can take on a whole question at once. A small one needs the work cut into smaller steps, with more of it checked by code. The extra cost of small models is in designing the system around them. In return they bring low costs, self-hosting and independence from any one company, which matter most to the institutions least able to pay for the work.

**Question tests are hard for an AI to write.** They are among the best ways to check how a question behaves, but even in simple cases an AI writes tests that are wrong for good reasons: a test on an answer the input rejects before marking, or a test meant to fail that is correct for some random variants. A failing test therefore does not fail the build on its own: the result is shown to the lecturer to confirm or reject.

**Entry requirements, for now.** Using the assistants in the application needs an account with an AI provider, a payment card and an internet connection, as well as a GitHub account for the banks. Keeping the banks in sync with Moodle needs the `qbank_gitsync` plugin on the Moodle site; without it, questions are downloaded and imported by hand. Small models on one's own computer and a web version with prepaid credit are meant to remove most of these.

**STACK changing under us.** STACK is actively developed, and a question bank must keep working across versions. While building STACKER we found that STACK's question tests skipped some multilingual questions without saying so, which we reported [TO CONFIRM: issue link]. STACK 4.15 now ships guidance written for AI authoring tools, which STACKER's assistants read [TO CONFIRM: do they read `AGENTS.md` and `stack_essentials.md` already?].

## Enablers

Thanks to David Stern, Santiago Borio, Georg Osang, Ben Davies, Danilo Lewański (University of Trieste) and Mike Obiero (Maseno University) [TO CONFIRM: list, and permission to name]. IDEMS not only enabled this project but embraced it. Chris Sangwin's feedback shaped how STACKER thinks about checking and trust [TO CONFIRM].

## What's next?

- **Trials with lecturers in real courses**, and the first evidence on learning, not only on questions.
- **Smaller, open models** on an institution's own server or laptop, and with a local STACK engine, working offline.
- **A web version** that needs no installation, with prepaid credit in place of an API key and a card.
- **Shared banks that grow with use.** Finished questions can be shared to the open bank, so that using the tool improves the banks for everyone.
- **Pipelines and checks from other groups**, loaded from their own repositories and combined.

STACKER is free and open source under GPL-3.0. The documentation and installers are at <https://michelepancera.github.io/STACKER/>, and the code is at <https://git.idems.international/IDEMSInternational/STACKER>. If you would like to try it on your own questions, write to [email] [TO CONFIRM: contact for the public page].
