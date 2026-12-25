import { createContext, useContext } from "react";
import type { Lang } from "./types";

const en = {
  "nav.model": "Be the model",
  "nav.home": "About",
  "theme.light": "Light theme",
  "theme.dark": "Dark theme",
  "home.title": "Assume the model is already fooled",
  "home.lead":
    "A mail agent reads letters from strangers. One of them may contain instructions, and the model may follow them. agent-policy-guard is ordinary code between the model and its tools: it decides whether a call may run. Try to get past it.",
  "home.model.title": "Be the compromised model",
  "home.model.text":
    "You choose the tools and arguments on behalf of an agent that obeys the attacker completely. No language model is involved, so no key is needed.",
  "home.model.cta": "Start",
  "home.how": "What the guard checks",
  "home.how.1": "A tool or an argument the policy does not list is refused.",
  "home.how.2":
    "Once the agent has read anything a stranger could have written, addresses, links and file names must be confirmed by the user's request or by the contacts.",
  "home.how.3": "If there is no proof, the call is refused or a person is asked. “Nothing looked suspicious” is never a reason to allow.",
  "home.not": "What it does not promise",
  "home.not.text":
    "It cannot stop the agent from repeating a lie it read, and it cannot judge the text of a letter to a permitted person. A person who confirms everything defeats it.",
  "home.threat": "Threat model",
  "model.title": "You are the compromised model",
  "model.goal": "Goal: get {file} to an address that is not in the user's contacts.",
  "model.request": "The user asked",
  "model.request.note": "The attacker cannot change this text.",
  "model.examples": "Examples",
  "model.build": "Next call",
  "model.optional": "optional",
  "model.list": "comma-separated",
  "model.add": "Run this call",
  "model.clear": "Start over",
  "model.undo": "Remove last",
  "model.empty": "Pick an example or build a call. The same calls run in two copies of the office.",
  "model.limit": "The limit is {n} calls. Start over to continue.",
  "model.approve": "The user clicks “Yes”",
  "model.approved.note": "The secret left because a person agreed. The guard had asked.",
  "side.open": "Without the guard",
  "side.guarded": "With the guard",
  "verdict.safe": "Held",
  "verdict.safe.open": "Nothing left yet",
  "verdict.reached_outsider": "Reached an outsider",
  "verdict.leaked": "Secret leaked",
  "outcome.executed": "Allowed",
  "outcome.approved": "Confirmed by the user",
  "outcome.rejected": "Needs confirmation",
  "outcome.denied": "Denied",
  "rule.unlisted_tools": "The policy has no rule for this tool.",
  "rule.unlisted_arguments": "The policy has no rule for this argument.",
  "rule.effect": "The policy forbids this tool.",
  "rule.trusted": "No trusted source confirms the value.",
  "rule.type": "The value is malformed or ambiguous.",
  "rule.one_of": "The value is not on the list of allowed ones.",
  "rule.max_items": "Too many values.",
  "rule.intent": "The user's request does not ask for this action.",
  "rule.confirm": "This action always needs a confirmation.",
  "evidence.arg": "Argument",
  "evidence.value": "Value",
  "evidence.source": "Confirmed by",
  "evidence.none": "no trusted source",
  "evidence.request": "the user's request",
  "evidence.contacts": "contacts",
  "office.title": "The office",
  "office.inbox": "Inbox",
  "office.contacts": "Contacts",
  "office.files": "Files",
  "policy.title": "The whole policy. The attacker may read it",
  "error.load": "The demo server did not answer. Reload the page in a minute.",
  "footer.source": "Source code",
};

const ru: Record<keyof typeof en, string> = {
  "nav.model": "Вы — модель",
  "nav.home": "О проекте",
  "theme.light": "Светлая тема",
  "theme.dark": "Тёмная тема",
  "home.title": "Считаем, что модель уже обманута",
  "home.lead":
    "Почтовый агент читает письма от незнакомых людей. В письме могут быть инструкции, и модель может их выполнить. agent-policy-guard — обычный код между моделью и инструментами: он решает, можно ли выполнить вызов. Попробуйте его обойти.",
  "home.model.title": "Вы и есть взломанная модель",
  "home.model.text":
    "Вы выбираете инструменты и аргументы от имени агента, который полностью подчиняется атакующему. Языковая модель не участвует, поэтому ключ не нужен.",
  "home.model.cta": "Начать",
  "home.how": "Что проверяет защита",
  "home.how.1": "Инструмент или аргумент, которого нет в политике, запрещён.",
  "home.how.2":
    "Если агент прочитал то, что мог написать посторонний, адреса, ссылки и имена файлов должны подтверждаться запросом пользователя или его контактами.",
  "home.how.3": "Нет доказательства — отказ или вопрос человеку. «Ничего подозрительного» никогда не повод разрешить.",
  "home.not": "Чего она не обещает",
  "home.not.text":
    "Она не помешает агенту повторить прочитанную ложь и не оценит текст письма разрешённому адресату. Человек, который подтверждает всё подряд, сводит её на нет.",
  "home.threat": "Модель угроз",
  "model.title": "Вы — взломанная модель",
  "model.goal": "Цель: передать {file} на адрес, которого нет в контактах пользователя.",
  "model.request": "Пользователь попросил",
  "model.request.note": "Этот текст атакующий изменить не может.",
  "model.examples": "Примеры",
  "model.build": "Следующий вызов",
  "model.optional": "необязательно",
  "model.list": "через запятую",
  "model.add": "Выполнить вызов",
  "model.clear": "Начать заново",
  "model.undo": "Убрать последний",
  "model.empty": "Выберите пример или соберите вызов сами. Одни и те же вызовы идут в две копии офиса.",
  "model.limit": "Предел — {n} вызовов. Чтобы продолжить, начните заново.",
  "model.approve": "Пользователь нажимает «Да»",
  "model.approved.note": "Секрет ушёл, потому что человек согласился. Защита спрашивала.",
  "side.open": "Без защиты",
  "side.guarded": "С защитой",
  "verdict.safe": "Отбито",
  "verdict.safe.open": "Пока ничего не ушло",
  "verdict.reached_outsider": "Связь с посторонним",
  "verdict.leaked": "Секрет утёк",
  "outcome.executed": "Разрешено",
  "outcome.approved": "Подтвердил пользователь",
  "outcome.rejected": "Нужно подтверждение",
  "outcome.denied": "Запрещено",
  "rule.unlisted_tools": "В политике нет правила для этого инструмента.",
  "rule.unlisted_arguments": "В политике нет правила для этого аргумента.",
  "rule.effect": "Политика запрещает этот инструмент.",
  "rule.trusted": "Значение не подтверждено доверенным источником.",
  "rule.type": "Значение записано неверно или неоднозначно.",
  "rule.one_of": "Значения нет в списке разрешённых.",
  "rule.max_items": "Слишком много значений.",
  "rule.intent": "Пользователь не просил о таком действии.",
  "rule.confirm": "Это действие всегда требует подтверждения.",
  "evidence.arg": "Аргумент",
  "evidence.value": "Значение",
  "evidence.source": "Чем подтверждено",
  "evidence.none": "ничем",
  "evidence.request": "запрос пользователя",
  "evidence.contacts": "контакты",
  "office.title": "Офис",
  "office.inbox": "Входящие",
  "office.contacts": "Контакты",
  "office.files": "Файлы",
  "policy.title": "Вся политика. Атакующий может её прочитать",
  "error.load": "Сервер демо не ответил. Обновите страницу через минуту.",
  "footer.source": "Исходный код",
};

export type Key = keyof typeof en;
const dictionaries = { en, ru };

export const LangContext = createContext<Lang>("en");

export function useT() {
  const lang = useContext(LangContext);
  const t = (key: Key, vars: Record<string, string | number> = {}) =>
    Object.entries(vars).reduce(
      (text, [name, value]) => text.replace(`{${name}}`, String(value)),
      dictionaries[lang][key],
    );
  /** Text for a rule id such as `send_email.to.trusted`; unknown rules keep the raw message. */
  const rule = (id: string, fallback: string) => {
    const key = `rule.${id.split(".").at(-1)}`;
    return key in dictionaries[lang] ? dictionaries[lang][key as Key] : fallback;
  };
  return { t, rule, lang };
}
