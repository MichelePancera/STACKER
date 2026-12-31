---
description: One question's page. It shows the student preview, its description, the versions, its open draft and where the draft stands, whether it is a community or a private question, and the buttons Edit, Change with the AI, Add to bank, Carry on with the AI, Download for Moodle, Mark as reviewed and Make it a community question (or Make it private), plus the … menu.
page: question
---
# A question

This is one question's page: you try it as a student, see its versions, and decide what to do with it. You open it from a title on [the bank's questions](questions.md), or from **See it** on a [draft](../glossary.md#draft).

![A question's page: its title and version, Edit as the filled button, and the student preview with its variant menu.](../assets/screens/question.png)

## What it shows

- **The head**: the title, **In your bank · v3** (how many [versions](../glossary.md#version) the bank holds), whether that version is **Reviewed by the AI** or **Put in the bank by a person** (adding a question yourself approves it), **Changed since review** or **Never reviewed** (as in the [Questions list](questions.md)), its ID number, tags and [category](../glossary.md#category).
- **Community or private**, on the bank's version: **Private question** (it stays in your bank, only the people who work on the bank see it) or **Community question** (it goes to the [open bank](settings.md#open-bank) too, with its description, so everyone's search can find it and start from it). Every question is private until someone makes it a community one. The choice is kept in the bank, so your colleagues see it too. Making it a community question sends it to the open bank on GitHub, where anyone can read it, under the CC BY-SA 4.0 licence and your GitHub name, with its description and its rough quality score. It goes as a pull request, and joins when a maintainer of the open bank accepts it, with **See it on GitHub** (an account that can add to the open bank sends it straight in). Everyone's search finds it after their next daily update and puts better questions first. You need to be signed in to GitHub ([Settings › GitHub](settings.md)). A question that was started from one in a community bank can't be shared, since those state no licence: it stays private. The line says where it is: "Sending to the open bank…", "In the open bank", or "Not sent to the open bank yet:" and why, with **Send again**. A copy still waiting has **Send now**. Making it private takes back a copy not sent yet; one already in the open bank stays there for its keepers to remove.
- **History**, at the top right: "History: version 3 of 3". It lists every version with its date, and a draft that isn't in the bank yet above them. **What changed in version 3**, at its foot (on a draft also a button, **What changed**, beside **Edit**), shows the lines that are different from the version before, part by part, and says so when nothing else is. An older version says "You're looking at version 1, not the current one." with **Go to current**.
- **The … menu** (More for this question): **Its plan**, **Make a copy** (a new question that starts as this one, to change by hand), **Rename** (its new name goes into the bank at once; a draft's opens in the editor), **Details** (its file, ID number, category, tags and the version shown), **Discard the draft…** when one is open (**Discard…** on the draft itself) and, for a question in the bank, **Move to…** and **Delete…**.
- **Who else is on it**: the issues the question is for, as links, and anyone else working on its draft, with **Ask on GitHub**. Nobody is locked out: you can still edit.
- **On a draft, where it stands**: its road. A draft with a [plan](../glossary.md#plan) is on Plan → Build → Review → In your bank. A draft without a plan has no road: **Add to bank** checks it with STACK and adds it. In a bank [linked to Moodle](../glossary.md#linked-to-moodle) the road ends at In Moodle. The draft's plan sits above the preview, folded ("The plan · 5 parts"), with **Edit the plan**.
- **The description**, on the bank's version: what the question is and how it works, folded under its first line ("Description · Find the slope of the tangent…"), above the preview. Open it to read its sections, or use **Edit the description**. When the bank has no description for the question, it shows the one kept on this computer, and says so: written from the question by an AI, or the plan agreed when the question was made. That one isn't in your bank until you save it.
- **Try it as a student**: the question as STACK shows it, with a badge saying which version this is. You can type answers, then **Check**, **Fill in correct answers** or **Start again**. **Variant** picks a [variant](../glossary.md#variant) and **New variant** shows another. **Language** appears when the question has several. **Own window** moves the preview into a window of its own, and **Hide** hides it. A GeoGebra applet stays blank here for now: try a GeoGebra question in Moodle.
- **Try several answers at once**, folded under the preview when the answers are typed: write an answer a line, right ones and wrong ones, and **Mark them all** shows what each one gets and what the student is told, on the variant in the preview. Change the question or the variant, and they are marked again by themselves. With several boxes, separate their answers with `;`; when the question has several [response trees](../glossary.md#potential-response-tree), each one's mark and feedback stand on a line of their own.
- **Its variants, side by side**, folded under the preview when there are several: the first six as students see them, each with its right answers; **Show more variants** draws six more. Two that come out the same say so, and a line says how many are different when some repeat. **Try this one** shows that variant in the preview. In the [editor](editor.md) each also has **Leave it out**: students then get only the others, once you add the question to the bank.
- **What was checked**, under the preview: one line says how many answers STACK tried, on how many variants, and whether each got the mark it should. Open it for the whole table; press a mark to see what was typed and why. On a draft it stands above the question, with some of the answers STACK tried: which got full marks, part of them, or none. A draft is checked as it shows; a question already in your bank, when you open this. A question with no [question tests](../glossary.md#question-tests) says so. It shows how the question marks, not that its mathematics is right.
- **How it is marked**, under the preview, open on a draft and folded on a question in your bank: the question variables as written, then each [response tree](../glossary.md#potential-response-tree) as a table, a row for each [node](../glossary.md#node). It says what the student's answer is compared with, the marks either way, which node comes next, and the feedback the student reads. It is read from the question itself, and is there wherever a question is previewed: in a review and in an analysis too.

Opening a question or choosing a version only shows it. Nothing is saved or charged.

## Buttons

What the head offers depends on what you are looking at:

| You are looking at | It says | Buttons |
|---|---|---|
| The bank's version | | **Edit** (filled), **Change with the AI**, **Improve**, **Download for Moodle**, **Mark as reviewed** (while it isn't) |
| An older version | | **Restore this version** (filled), **Edit**, which opens that version in [the editor](editor.md) |
| The bank's version, with a draft open | "A draft of this question is open." | **See the draft**, **Download for Moodle** |
| The draft | "Draft · not in your bank yet" | **Add to bank** (filled), **Edit**, **Improve**, **Carry on with the AI**, **Download for Moodle** |
| A draft with only its plan | "Only the plan so far: the question isn't written yet." | **Carry on with the AI** (filled), **Write it myself** (**Edit** for a question already in the bank), **Its plan** |
| A draft with nothing written | "Nothing is written on this draft yet." | **Write it myself** (or **Edit**), **Carry on with the AI** |

- **Restore this version** puts the older version shown on a draft, as it was. The bank changes only when you press **Add to bank**.
- **Edit** opens the version shown in [the editor](editor.md).
- **Change with the AI** opens [New question](new_question.md), set up to change this question.
- **Improve** looks for what could be better in the question as it stands, and lists it already ticked: a right answer marked wrong, a usual mistake that gets no feedback, unclear words, a missing [plan](../glossary.md#plan). You untick what you don't want, then **Improve it** makes the changes on a draft. When there is nothing to improve, it says so. See [An analysis](analysis.md#improve-one-question-or-a-few). It needs an AI key.
- **Carry on with the AI** starts the Planner on the draft and opens [Writing with the AI](conversation.md). It needs an AI key. If it can't start, it says why beside the button. While an assistant is already on the draft, for example in a batch, the button is **Open it** and goes to that conversation.
- **Download for Moodle** gives this question as a file to import into Moodle.
- **Mark as reviewed** records that you looked at the bank's version shown and approve it: one change to the bank, made as you, so your team sees it. It shows only while that version isn't reviewed. If the bank has a newer version than the one on your screen, nothing is marked and the page says so: look at the new one first. A question added with **Add to bank** is marked by that already.
- **Add to bank** makes the draft the bank's current version. STACK checks the draft while you look at it, with the question's own [question tests](../glossary.md#question-tests) on several variants: **Checked, ready to add** means it won't be checked again when you press. If a test fails, nothing changes: the tests are listed, with **Add anyway**. The first time a question goes in, it also asks whether it is a [Community question](../glossary.md#community-question) (it goes to the open bank too, with its description, so everyone's search can find it) or a [Private question](../glossary.md#private-question) (it stays in your bank), with **Private question** picked (**Community question** for a question that is one already), until you have answered **Private question** once in this bank, or the bank has a default for it ([Overview › Settings](overview.md)). Otherwise it asks a second time only when the draft closes an issue or someone else is working on it. If the bank's default is **Always community**, a line beside the button says it goes in as a community question.
- **Make it a community question** (on a private question) or **Make it private** (on a community one): changes which it is, after a confirm that says what changes. The change is saved in the bank, in your name. Making it private takes its copy waiting on this computer out, and its new versions don't go to the open bank.

!!! note "You decide"
    Nothing of your bank goes to the open bank unless someone who works on it makes the question a community question, at **Add to bank** or here. **Add to bank** is your call. Until you press it, colleagues and downloads keep getting the bank's version. **Add anyway** puts a question in even though its own tests fail.

On a draft, **Download for Moodle** gives the draft itself, so you can try it in Moodle before it is in your bank, and **… › Discard…** throws the draft away after asking you once: a question already in your bank stays as it is there.

When the draft holds several questions written together, a row under the buttons names them: click one, or **Next**. **Add all 4 to bank**, **Download for Moodle** and **Print** take them all; **… › Discard…** leaves out only the one you are looking at. They keep the order you asked for them in. Once they are in the bank, **Download all 4 for Moodle** gives them as one file.

After **Add to bank**, a Next bar says "Done. “…” is in your bank." with **Download for Moodle**, a way back to where you came from, **Edit** and **Write another**.

Changed by hand and it has a description? Under the Next bar, one small AI call checks whether the description (its [plan](../glossary.md#plan), once it is in the bank) still fits your changes ("Checking whether its description still fits your changes…"). If a few words should change, it shows them, now and after, with **Apply** and **Leave it**. Nothing changes unless you press **Apply**, which is one change to your bank, made as you. Otherwise it says "Its description still fits your changes." With no AI key set up, it says the description wasn't checked. It runs only here, when the question goes in, never on **Save draft**.

## Next

- Change it by hand: [The editor](editor.md). Change it with the AI: [New question](new_question.md).
- Read or change what it should do: [A plan](plan.md).
- Get it into your course: [Get questions into Moodle](../tasks/get-into-moodle.md).

## See also

- [Change a question](../tasks/change-a-question.md)
- [Banks, drafts and versions](../concepts/banks-and-versions.md)
