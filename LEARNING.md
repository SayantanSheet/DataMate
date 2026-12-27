# What I learned

Each point is something that really happened in this project.

## A prompt is advice, code is the lock
I asked the model to use only numbers from the result. Most of the time it did. "Most of the time" is not a guarantee, so code now checks every number, filter and label. The prompt makes good answers likely; the code makes certain mistakes impossible. If a rule matters, write it as code and test it.

## The secret in /proc/1/environ
The sandbox cleared the environment of the program inside it, so I thought the API keys were safe. But bubblewrap itself is visible in the sandbox as process 1, and `/proc/1/environ` shows the environment *it* was started with: my Groq key and database password. The fix is to start bubblewrap with an almost empty environment.
**Lesson:** test each layer with the other layers switched off. The code check would have hidden this hole.

## "Understood as" did not show what was missing
For a follow-up, DataMate shows how it understood the question. In one chat the model forgot the year. The line looked fine and said nothing about it, because the same model that forgot the year also wrote the line.
**Lesson:** a model can't report its own mistake. The filters are now read from the code that ran, and lost ones are put back.

## Right numbers, wrong words
"Dips in February, June, August and November." Every number in that answer was right, so the number check passed. But revenue also fell in May. I only saw it because I looked at the chart.
**Lesson:** a check proves only what it checks. Rises, falls, highest and lowest are now computed from the table.

## The import nobody wrote
`.strftime()` on a date failed in the sandbox with "import of 'time' is not allowed", although the code had no such import. Python imports `time` by itself inside that function. The model tried three times and could not know why. This cost one held-out question.
**Lesson:** a strict security rule can break honest code. The internal import is now allowed, `import time` in generated code is still blocked, and both have a test.

## The button that uploads your data
Plotly charts come with a toolbar. One of its default buttons sends the chart, with its data, to plotly.com. For a tool that promises to keep data on your computer, that is a leak with a friendly icon. The page now has a fixed list of buttons, and a browser test checks that it contacts nobody else.
**Lesson:** read the defaults of every library.

## Messy data
A town was typed as "Oakhaven", "oakhaven" and "OAKHAVEN". The model grouped by the raw text, so the total was too low. Every check passed, because the number really was computed. Now the profile step looks for names that differ only by case or spaces, code combines them on a copy inside the sandbox, and a note under the answer says so.
**Lesson:** look for problems in the data before the first question, and tell the user what was done about them. Silent cleaning is as bad as no cleaning: exact copies of rows are reported but still counted, because two equal sales can both be real.

## A safety line can be wrong too
"Filters used" said "2025, M". The "M" came from `to_period('M')`, which only groups by month. In other answers it left out "January to March", because the code counted the rows of a condition instead of selecting them. The answers were right, but the line that should help people to check them was not.
**Lesson:** test the safety feature with real programs of the model, not only with examples I made up. If the line can't explain a condition, it now points to the code instead of guessing.

## Honest evals
- **Write the questions before tuning.** Otherwise you write questions that you already pass.
- **DEV is for improving, held-out is for measuring.** DEV reached 40/40 because I worked on it. That number says little about new questions.
- **Run the held-out set once.** After a look at the failures, it is just another DEV set. The strftime bug is fixed, but the score stays 17/18.
- **14/16 is the fair follow-up score.** After the fix it is 16/16 on the same questions, which only shows that the fix works.
- **Read the answers, not only the score.** The grader once passed an answer that said "there is no second-highest state".
- **Small sets are uncertain.** 17/18 sounds like 94%, but the true value could be anywhere from about 74% to 99%.
- **Say who wrote the questions.** Mine were drafted with an AI coding assistant that also helped to build the agent. Questions from real users would be a harder test.
- **The last held-out run still taught me something.** 19/20 and 4/5. The model did not add up "Oakhaven" and "OAKHAVEN". No lock caught it, because the too low total really was computed.
- **References can be wrong too.** One of the four failed answers was right for the file as it is; my reference was too strict. I wrote that down and left the score alone.
- **A fix does not change an old score.** After v2 I fixed the spellings and the filter line. The failed conversation is right now, but the official result stays 19/20 and 4/5. Only new questions could show a better score.
