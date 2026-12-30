import type { CategoryItem } from "../api/client";
import { departmentName, type AppLanguage, type ProblemName } from "../i18n/translations";

type Words = {
  title: string;
  lead: string;
  signs: Array<[title: string, text: string]>;
  closed: string;
  again: string;
  daysTitle: string;
  day: string;
  days: string;
  goesTo: string;
  nameTitle: string;
  nameText: string;
  hide: string;
  show: string;
  person: string;
  hidden: string;
  sayTitle: string;
  parts: Record<Part, string>;
  another: string;
  said: Array<{ words: Array<[text: string, part?: Part]>; problem: ProblemName }>;
  worries: Array<[question: string, answer: string]>;
  endTitle: string;
  tellUs: string;
  officers: string;
  note: string;
  map: string;
  close: string;
};

export type Part = "what" | "where" | "since";

export const LANDING: Record<AppLanguage, Words> = {
  en: {
    title: "Say it once. Count the days.",
    lead: "Tell the district what is broken near you. The right department gets a fixed number of days to repair it.",
    signs: [
      ["You say it", "Speak, type or send a photo. In Marathi, Hindi or English, at any hour."],
      ["The right office gets it", "Your complaint goes to the department that does this work. If it is unclear or serious, an officer reads it first."],
      ["Someone comes to fix it", "A field worker gets the job. You always see how many days are left."],
      ["You have the last word", "Is it really fixed? Only you can close the complaint."],
    ],
    closed: "You said yes. The complaint is closed.",
    again: "Then it opens again, and an officer checks the work.",
    daysTitle: "How many days does yours get?",
    day: "day",
    days: "days",
    goesTo: "Goes to",
    nameTitle: "Your name can stay hidden",
    nameText: "Hide it, and the officer works on the problem without seeing who sent it. For matters such as women's safety it is always hidden.",
    hide: "Hide my name",
    show: "Show my name",
    person: "Asha Patil",
    hidden: "Hidden",
    sayTitle: "Say it the way you would tell a neighbour",
    parts: { what: "What is wrong", where: "Where", since: "Since when" },
    another: "Hear another",
    said: [
      { problem: "light", words: [["In "], ["Taroda village", "where"], [" the "], ["street light is off", "what"], [" "], ["for four days", "since"], ["."]] },
      { problem: "garbage", words: [["Nobody has "], ["picked up the garbage", "what"], [" in "], ["Vazirabad", "where"], [" "], ["for three days", "since"], ["."]] },
      { problem: "water", words: [["No water in the tap", "what"], [" in "], ["CIDCO", "where"], [" "], ["for a week", "since"], ["."]] },
    ],
    worries: [
      ["What if nobody comes in time?", "It turns red, and the district's officers are warned about the late case."],
      ["What if I do not want to write?", "Speak. Takrarsathi listens in Marathi, Hindi and English, and reads its answer aloud."],
      ["What if I do not want to give my number?", "Start without one. You can follow the complaint on the same phone."],
    ],
    endTitle: "It starts with one sentence.",
    tellUs: "Report a problem",
    officers: "Officer sign in",
    note: "A working prototype by Team Dranzer for HackFusion 4.0. It is not an official government service. The names, limits and complaints shown are sample data.",
    map: "Map",
    close: "Close",
  },
  mr: {
    title: "एकदा सांगा. दिवस मोजा.",
    lead: "तुमच्या भागात काय बिघडलंय ते सांगा. ते दुरुस्त करायला योग्य विभागाला ठरावीक दिवस मिळतात.",
    signs: [
      ["तुम्ही सांगता", "बोला, लिहा किंवा फोटो पाठवा. मराठी, हिंदी किंवा इंग्रजीत, कोणत्याही वेळी."],
      ["योग्य कार्यालयाला मिळते", "हे काम करणाऱ्या विभागाकडे तक्रार जाते. ती अस्पष्ट किंवा गंभीर असेल, तर आधी अधिकारी वाचतात."],
      ["कर्मचारी दुरुस्तीला येतो", "काम कर्मचाऱ्याला दिलं जातं. किती दिवस बाकी आहेत ते तुम्हाला कायम दिसतं."],
      ["शेवटचा शब्द तुमचा", "काम खरंच झालं का? तक्रार फक्त तुम्हीच बंद करू शकता."],
    ],
    closed: "तुम्ही हो म्हणालात. तक्रार बंद झाली.",
    again: "मग तक्रार पुन्हा उघडते आणि अधिकारी काम तपासतात.",
    daysTitle: "तुमच्या कामाला किती दिवस?",
    day: "दिवस",
    days: "दिवस",
    goesTo: "कोणाकडे जाते",
    nameTitle: "तुमचं नाव लपवता येतं",
    nameText: "नाव लपवलं की तक्रार कोणी केली ते अधिकाऱ्यांना दिसत नाही. महिला सुरक्षेसारख्या विषयांत नाव नेहमीच लपलेलं असतं.",
    hide: "माझं नाव लपवा",
    show: "माझं नाव दाखवा",
    person: "आशा पाटील",
    hidden: "लपवलं आहे",
    sayTitle: "शेजाऱ्याला सांगता तसंच सांगा",
    parts: { what: "काय बिघडलंय", where: "कुठे", since: "कधीपासून" },
    another: "दुसरं ऐका",
    said: [
      { problem: "light", words: [["तरोडा गावात", "where"], [" "], ["रस्त्यावरचा दिवा", "what"], [" "], ["चार दिवसांपासून", "since"], [" बंद आहे."]] },
      { problem: "garbage", words: [["वजिराबादमध्ये", "where"], [" "], ["तीन दिवसांपासून", "since"], [" "], ["कचरा उचलला नाही", "what"], ["."]] },
      { problem: "water", words: [["सिडकोमध्ये", "where"], [" "], ["आठवड्यापासून", "since"], [" "], ["नळाला पाणी येत नाही", "what"], ["."]] },
    ],
    worries: [
      ["वेळेत कोणी आलं नाही तर?", "तक्रार लाल रंगात दिसते आणि उशीर झाल्याची सूचना जिल्ह्याच्या अधिकाऱ्यांना मिळते."],
      ["लिहायचं नसेल तर?", "बोला. तक्रारसाथी मराठी, हिंदी आणि इंग्रजी ऐकतं आणि उत्तर वाचून दाखवतं."],
      ["नंबर द्यायचा नसेल तर?", "नंबर न देता सुरू करा. त्याच फोनवर तक्रार पुढे पाहता येते."],
    ],
    endTitle: "सुरुवात एका वाक्याने होते.",
    tellUs: "तक्रार सांगा",
    officers: "अधिकारी लॉगिन",
    note: "HackFusion 4.0 साठी Team Dranzer ने बनवलेला नमुना. ही अधिकृत सरकारी सेवा नाही. इथली नावं, मुदती आणि तक्रारी नमुन्यासाठी आहेत.",
    map: "नकाशा",
    close: "बंद करा",
  },
  hi: {
    title: "एक बार बताइए. दिन गिनिए.",
    lead: "आपके इलाके में क्या ख़राब है, बताइए. उसे ठीक करने के लिए सही विभाग को तय दिन मिलते हैं.",
    signs: [
      ["आप बताते हैं", "बोलिए, लिखिए या फ़ोटो भेजिए. मराठी, हिन्दी या अंग्रेज़ी में, किसी भी समय."],
      ["सही दफ़्तर को मिलती है", "शिकायत उसी विभाग को जाती है जो यह काम करता है. बात साफ़ न हो या गंभीर हो, तो पहले अधिकारी पढ़ते हैं."],
      ["कर्मचारी ठीक करने आता है", "काम कर्मचारी को दिया जाता है. कितने दिन बाकी हैं, यह आपको हमेशा दिखता है."],
      ["आख़िरी बात आपकी", "क्या काम सच में हो गया? शिकायत सिर्फ़ आप ही बंद कर सकते हैं."],
    ],
    closed: "आपने हाँ कहा. शिकायत बंद हो गई.",
    again: "तब शिकायत फिर खुलती है और अधिकारी काम जाँचते हैं.",
    daysTitle: "आपके काम को कितने दिन?",
    day: "दिन",
    days: "दिन",
    goesTo: "किसे जाती है",
    nameTitle: "आपका नाम छिपा रह सकता है",
    nameText: "नाम छिपाने पर अधिकारी को नहीं दिखता कि शिकायत किसने की. महिला सुरक्षा जैसे मामलों में नाम हमेशा छिपा रहता है.",
    hide: "मेरा नाम छिपाइए",
    show: "मेरा नाम दिखाइए",
    person: "आशा पाटिल",
    hidden: "छिपाया गया",
    sayTitle: "वैसे ही बताइए जैसे पड़ोसी को बताते हैं",
    parts: { what: "क्या ख़राब है", where: "कहाँ", since: "कब से" },
    another: "दूसरा सुनिए",
    said: [
      { problem: "light", words: [["तरोडा गाँव में", "where"], [" "], ["सड़क की लाइट", "what"], [" "], ["चार दिन से", "since"], [" बंद है."]] },
      { problem: "garbage", words: [["वजीराबाद में", "where"], [" "], ["तीन दिन से", "since"], [" "], ["कचरा नहीं उठा", "what"], ["."]] },
      { problem: "water", words: [["सिडको में", "where"], [" "], ["एक हफ़्ते से", "since"], [" "], ["नल में पानी नहीं आ रहा", "what"], ["."]] },
    ],
    worries: [
      ["समय पर कोई न आए तो?", "शिकायत लाल रंग में दिखती है और देरी की सूचना ज़िले के अधिकारियों को मिलती है."],
      ["लिखना न चाहें तो?", "बोलिए. तक्रारसाथी मराठी, हिन्दी और अंग्रेज़ी सुनता है और जवाब पढ़कर सुनाता है."],
      ["नंबर न देना चाहें तो?", "बिना नंबर के शुरू कीजिए. उसी फ़ोन पर शिकायत आगे देख सकते हैं."],
    ],
    endTitle: "शुरुआत एक वाक्य से होती है.",
    tellUs: "शिकायत बताइए",
    officers: "अधिकारी लॉगिन",
    note: "HackFusion 4.0 के लिए Team Dranzer का बनाया नमूना. यह आधिकारिक सरकारी सेवा नहीं है. यहाँ के नाम, समय सीमाएँ और शिकायतें नमूने के लिए हैं.",
    map: "नक्शा",
    close: "बंद करें",
  },
};

/** [kind, department, days]. The days come from the server when it answers; these are the same numbers for when it does not. */
const LIMITS: Record<ProblemName, [category: string, department: string, days: number]> = {
  water: ["C004", "D002", 5],
  light: ["C009", "D005", 5],
  road: ["C001", "D001", 5],
  garbage: ["C006", "D003", 2],
  drain: ["C008", "D003", 2],
  power: ["C010", "D005", 1],
};

/** English names for when the server has not answered yet. */
const DEPARTMENTS: Record<string, string> = {
  D001: "Public Works Department",
  D002: "Water Supply Department",
  D003: "Sanitation Department",
  D005: "Electricity Distribution Department",
};

export function limitOf(problem: ProblemName, categories: CategoryItem[], language: AppLanguage) {
  const [categoryId, departmentId, usual] = LIMITS[problem];
  const live = categories.find((c) => c.category_id === categoryId);
  return { days: live?.sla_days ?? usual, department: departmentName(departmentId, language, live?.responsible_department ?? DEPARTMENTS[departmentId]) };
}
