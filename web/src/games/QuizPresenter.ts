import type { GamePresenter, GameSurface } from "./GameSurface.ts";
import { element, paragraph } from "../ui/dom.ts";
import {
  numeric,
  pageItems,
  record,
  textPages,
  values,
  wording,
} from "../ui/model.ts";

/** Quiz projection and accessible controls. */
export class QuizPresenter implements GamePresenter {
  render(surface: GameSurface): void {
    surface.score.textContent = `Frage ${numeric(surface.data.index) + 1} von 10 · ${numeric(surface.data.score)} richtig`;
    const questions = textPages(wording(surface.data.question), 90);
    const qPage = Math.min(
      questions.length - 1,
      surface.draft.pages.get("question") ?? 0,
    );
    const question = element("div", "quiz-question");
    question.style.backgroundImage = `url("${surface.assets.url(surface.assets.gameKey(surface.id, "question-header"))}")`;
    question.append(element("h3", "", questions[qPage]));
    surface.content.append(
      question,
      surface.pager("question", questions.length, 1),
    );
    const answers = values(surface.data.answers);
    const size = answers.some((a) => wording(record(a).text).length > 75)
      ? 2
      : 4;
    const choices = element("div", "quiz-answers");
    for (const raw of pageItems(
      answers,
      surface.draft.pages.get("answers") ?? 0,
      size,
    )) {
      const answer = record(raw);
      const node = surface.control(wording(answer.text), "answer", answer.id);
      node.disabled ||=
        surface.data.selected !== null && surface.data.selected !== undefined;
      if (surface.data.selected === answer.id) node.classList.add("chosen");
      if (surface.data.revealed && surface.data.correct === answer.id)
        node.classList.add("correct");
      const motif =
        surface.data.revealed && surface.data.correct === answer.id
          ? "result-correct"
          : surface.data.revealed && surface.data.selected === answer.id
            ? "result-incorrect"
            : surface.data.selected === answer.id
              ? "answer-selected"
              : "answer-neutral";
      node.prepend(
        surface.assets.gameImage(surface.id, motif, "", "quiz-answer-motif"),
      );
      choices.append(node);
    }
    surface.content.append(
      choices,
      surface.pager("answers", answers.length, size),
    );
    const explanation = wording(surface.data.explanation);
    if (surface.data.revealed && explanation) {
      const pages = textPages(explanation, 150);
      const index = Math.min(
        pages.length - 1,
        surface.draft.pages.get("explanation") ?? 0,
      );
      surface.content.append(
        paragraph(pages[index] ?? "", "quiz-explanation"),
        surface.pager("explanation", pages.length, 1),
      );
    }
    if (surface.data.revealed && surface.data.finished)
      surface.content.append(
        surface.assets.gameImage(
          surface.id,
          "round-complete",
          "Fragerunde beendet",
          "quiz-completion",
        ),
      );
    if (surface.data.revealed)
      surface.content.append(
        surface.control(
          surface.data.finished ? "Neue Fragerunde" : "Weiter",
          "next",
        ),
      );
    surface.status.textContent = surface.data.busy
      ? "Die Katze überlegt …"
      : surface.data.revealed
        ? surface.data.correct === surface.data.selected
          ? "Richtig!"
          : "Diesmal nicht ganz."
        : "Welche Antwort stimmt?";
  }
}
