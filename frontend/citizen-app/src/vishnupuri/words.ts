import type { AppLanguage, ProblemName } from "../i18n/translations";

export type State = "waiting" | "fixing" | "late" | "fixed";
type By<T> = Record<AppLanguage, T>;

/** Sample complaints. Where they stand is in public/vishnupuri/world.json: always beside a real road. `days` is left, or late when below zero. */
export const COMPLAINTS: Array<{ problem: ProblemName; state: State; days: number; place: By<string>; said: By<string> }> = [
  { problem: "light", state: "fixing", days: 2, place: { en: "College gate road", mr: "कॉलेज गेट रस्ता", hi: "कॉलेज गेट रोड" },
    said: { en: "The light by the college gate is off. We walk back to the hostel in the dark.", mr: "कॉलेज गेटजवळचा दिवा बंद आहे. आम्ही अंधारात वसतिगृहावर परत जातो.", hi: "कॉलेज गेट के पास की लाइट बंद है. हम अँधेरे में हॉस्टल लौटते हैं." } },
  { problem: "road", state: "waiting", days: 5, place: { en: "Latur–Nanded highway", mr: "लातूर–नांदेड महामार्ग", hi: "लातूर–नांदेड हाईवे" },
    said: { en: "There is a deep pothole where the service road meets the highway.", mr: "सर्व्हिस रोड महामार्गाला मिळतो तिथे खोल खड्डा आहे.", hi: "सर्विस रोड जहाँ हाईवे से मिलती है, वहाँ गहरा गड्ढा है." } },
  { problem: "garbage", state: "fixed", days: 0, place: { en: "Vishnupuri lanes", mr: "विष्णुपुरीतील गल्ली", hi: "विष्णुपुरी की गली" },
    said: { en: "Nobody has picked up the garbage in our lane for three days.", mr: "आमच्या गल्लीतला कचरा तीन दिवसांपासून उचललेला नाही.", hi: "हमारी गली से तीन दिन से कचरा नहीं उठा." } },
  { problem: "drain", state: "late", days: -2, place: { en: "East side of the campus", mr: "कॅम्पसची पूर्व बाजू", hi: "कैंपस का पूर्वी हिस्सा" },
    said: { en: "The drain is blocked and the water stands on the road.", mr: "नाली तुंबली आहे आणि पाणी रस्त्यावर साचतं.", hi: "नाली जाम है और पानी सड़क पर जमा रहता है." } },
  { problem: "water", state: "fixing", days: 1, place: { en: "Old Vishnupuri", mr: "जुनी विष्णुपुरी", hi: "पुरानी विष्णुपुरी" },
    said: { en: "No water has come to the tap since Monday.", mr: "सोमवारपासून नळाला पाणी आलेलं नाही.", hi: "सोमवार से नल में पानी नहीं आया." } },
  { problem: "power", state: "fixed", days: 0, place: { en: "Hospital road", mr: "रुग्णालय रस्ता", hi: "अस्पताल रोड" },
    said: { en: "The power goes off every evening.", mr: "रोज संध्याकाळी वीज जाते.", hi: "रोज़ शाम को बिजली चली जाती है." } },
];

/** Real places, with their middle in metres from the main building of the college. */
export const PLACES: Array<{ id: string; at: [number, number]; far: number; name: By<string>; text: By<string> }> = [
  { id: "sggs", at: [-12, -18], far: 300, name: { en: "SGGS engineering college", mr: "एसजीजीएस अभियांत्रिकी महाविद्यालय", hi: "एसजीजीएस इंजीनियरिंग कॉलेज" },
    text: { en: "Shri Guru Gobind Singhji Institute of Engineering and Technology. The middle of this map, and the home of HackFusion 4.0, where Takrarsathi was built.", mr: "श्री गुरु गोबिंद सिंगजी अभियांत्रिकी व तंत्रज्ञान संस्था. या नकाशाचा मध्य, आणि जिथे तक्रारसाथी तयार झालं त्या HackFusion 4.0 चं ठिकाण.", hi: "श्री गुरु गोबिंद सिंहजी इंजीनियरिंग एवं प्रौद्योगिकी संस्थान. इस नक्शे का केंद्र, और HackFusion 4.0 की जगह, जहाँ तक्रारसाथी बना." } },
  { id: "hospital", at: [-235, 85], far: 330, name: { en: "Government medical college", mr: "शासकीय वैद्यकीय महाविद्यालय", hi: "सरकारी मेडिकल कॉलेज" },
    text: { en: "Dr. Shankarrao Chavan Government Medical College and its hospital, across the road from the campus.", mr: "डॉ. शंकरराव चव्हाण शासकीय वैद्यकीय महाविद्यालय आणि रुग्णालय, कॅम्पसच्या समोर.", hi: "डॉ. शंकरराव चव्हाण सरकारी मेडिकल कॉलेज और अस्पताल, कैंपस के सामने." } },
  { id: "canal", at: [280, -160], far: 360, name: { en: "The canal", mr: "कालवा", hi: "नहर" },
    text: { en: "It runs along the east side of the college and under the highway.", mr: "तो कॉलेजच्या पूर्वेकडून वाहतो आणि महामार्गाखालून जातो.", hi: "यह कॉलेज के पूर्व से बहती है और हाईवे के नीचे से गुज़रती है." } },
];

type Words = {
  fly: string; place: string; enter: string; lead: string; loading: string;
  drag: string; dragTouch: string; zoom: string; zoomTouch: string; pins: [string, string]; skip: string;
  follow: string; complaints: string; all: string; states: Record<State, string>;
  soundOn: string; soundOff: string; hidePins: string; showPins: string; night: string; day: string; earlier: string; later: string;
  stood: (n: string) => string; how: string; sample: string; real: string; previous: string; next: string; done: string;
  closedBy: string; report: string; track: string; trackNote: string; flat: string; world: string; sources: string; drawn: string;
};

export const WORDS: By<Words> = {
  en: {
    fly: "Fly to", place: "Nanded", enter: "Explore Vishnupuri in 3D", loading: "Loading", lead: "This is Vishnupuri, built from what satellites see. Turn on the sound for the full visit.",
    drag: "click and drag to look around", dragTouch: "drag with a finger to look around", zoom: "scroll to go closer or farther", zoomTouch: "pinch to go closer or farther", pins: ["open a pin", "to read a complaint"], skip: "Skip",
    follow: "Follow one complaint", complaints: "Complaints", all: "Back to all", states: { waiting: "Waiting", fixing: "Being fixed", late: "Late", fixed: "Fixed" },
    soundOn: "Turn on the sound", soundOff: "Turn off the sound", hidePins: "Hide the pins", showPins: "Show the pins", night: "Night", day: "Day", earlier: "One year earlier", later: "One year later",
    stood: (n) => `${n} of the buildings on this map stood here`, how: "How it works", sample: "Sample complaint", real: "Real place", previous: "Previous", next: "Next", done: "Finish",
    closedBy: "The citizen said yes, and the complaint is closed.", report: "Report a problem", track: "Track my complaint", trackNote: "Use the mobile number that you complained with. A complaint without a number opens only on the device where you made it, while you are still signed in there.", flat: "This browser cannot show the 3D map. You can still report a problem.",
    world: "3D map of Vishnupuri", sources: "Where the map comes from", drawn: "Buildings, their heights and years, trees, roads, water and power lines come from satellite and map data. Colours, vehicles, people and street lights are drawn. The complaints are samples.",
  },
  mr: {
    fly: "चला", place: "नांदेडला", enter: "विष्णुपुरी 3D मध्ये पाहा", loading: "उघडत आहे", lead: "ही विष्णुपुरी, उपग्रहांना दिसते तशी उभी केलेली. पूर्ण अनुभवासाठी आवाज सुरू करा.",
    drag: "फिरण्यासाठी माऊसने ओढा", dragTouch: "फिरण्यासाठी बोटाने ओढा", zoom: "जवळ किंवा दूर जाण्यासाठी स्क्रोल करा", zoomTouch: "जवळ किंवा दूर जाण्यासाठी दोन बोटं वापरा", pins: ["खुणेवर दाबा", "आणि तक्रार वाचा"], skip: "पुढे जा",
    follow: "एका तक्रारीसोबत चला", complaints: "तक्रारी", all: "सर्व दाखवा", states: { waiting: "वाट पाहत आहे", fixing: "काम सुरू आहे", late: "उशीर झाला", fixed: "काम झालं" },
    soundOn: "आवाज सुरू करा", soundOff: "आवाज बंद करा", hidePins: "खुणा लपवा", showPins: "खुणा दाखवा", night: "रात्र", day: "दिवस", earlier: "एक वर्ष आधी", later: "एक वर्ष नंतर",
    stood: (n) => `या नकाशावरच्या इमारतींपैकी ${n} तेव्हा इथे होत्या`, how: "हे कसं चालतं", sample: "नमुना तक्रार", real: "खरं ठिकाण", previous: "मागे", next: "पुढे", done: "पूर्ण",
    closedBy: "नागरिक हो म्हणाले आणि तक्रार बंद झाली.", report: "तक्रार सांगा", track: "माझी तक्रार पाहा", trackNote: "ज्या मोबाईल नंबरवरून तक्रार केली तोच नंबर लिहा. नंबर न देता केलेली तक्रार फक्त त्याच फोन किंवा संगणकावर, लॉग आउट होईपर्यंत दिसते.", flat: "या ब्राउझरमध्ये 3D नकाशा दिसू शकत नाही. तक्रार मात्र सांगता येते.",
    world: "विष्णुपुरीचा 3D नकाशा", sources: "नकाशा कुठून आला", drawn: "इमारती, त्यांची उंची आणि वर्षं, झाडं, रस्ते, पाणी आणि वीजवाहिन्या उपग्रह आणि नकाशाच्या माहितीतून आल्या आहेत. रंग, वाहनं, माणसं आणि रस्त्यावरचे दिवे चितारलेले आहेत. तक्रारी नमुन्यासाठी आहेत.",
  },
  hi: {
    fly: "चलिए", place: "नांदेड", enter: "विष्णुपुरी को 3D में देखिए", loading: "खुल रहा है", lead: "यह विष्णुपुरी है, वैसी ही जैसी उपग्रह देखते हैं. पूरे अनुभव के लिए आवाज़ चालू कीजिए.",
    drag: "घूमने के लिए माउस से खींचिए", dragTouch: "घूमने के लिए उँगली से खींचिए", zoom: "पास या दूर जाने के लिए स्क्रोल कीजिए", zoomTouch: "पास या दूर जाने के लिए दो उँगलियाँ चलाइए", pins: ["निशान दबाइए", "और शिकायत पढ़िए"], skip: "आगे बढ़िए",
    follow: "एक शिकायत के साथ चलिए", complaints: "शिकायतें", all: "सब दिखाइए", states: { waiting: "इंतज़ार में", fixing: "काम चल रहा है", late: "देर हो गई", fixed: "काम हो गया" },
    soundOn: "आवाज़ चालू कीजिए", soundOff: "आवाज़ बंद कीजिए", hidePins: "निशान छिपाइए", showPins: "निशान दिखाइए", night: "रात", day: "दिन", earlier: "एक साल पहले", later: "एक साल बाद",
    stood: (n) => `इस नक्शे की इमारतों में से ${n} तब यहाँ थीं`, how: "यह कैसे काम करता है", sample: "नमूना शिकायत", real: "असली जगह", previous: "पीछे", next: "आगे", done: "समाप्त",
    closedBy: "नागरिक ने हाँ कहा और शिकायत बंद हो गई.", report: "शिकायत बताइए", track: "मेरी शिकायत देखिए", trackNote: "जिस मोबाइल नंबर से शिकायत की थी वही नंबर लिखिए. बिना नंबर की शिकायत सिर्फ़ उसी फ़ोन या कंप्यूटर पर, लॉग आउट होने तक दिखती है.", flat: "इस ब्राउज़र में 3D नक्शा नहीं दिख सकता. शिकायत फिर भी बताई जा सकती है.",
    world: "विष्णुपुरी का 3D नक्शा", sources: "नक्शा कहाँ से आया", drawn: "इमारतें, उनकी ऊँचाई और साल, पेड़, सड़कें, पानी और बिजली की लाइनें उपग्रह और नक्शे के डेटा से आई हैं. रंग, गाड़ियाँ, लोग और सड़क की लाइटें बनाई गई हैं. शिकायतें नमूने हैं.",
  },
};

/** The licences ask for these names. Keep them. */
export const SOURCES: Array<[name: string, link: string]> = [
  ["© OpenStreetMap contributors, Overture Maps Foundation", "https://www.openstreetmap.org/copyright"],
  ["Google Open Buildings (CC BY 4.0)", "https://sites.research.google/gr/open-buildings/"],
  ["Microsoft Building Footprints", "https://github.com/microsoft/GlobalMLBuildingFootprints"],
  ["Canopy height: Meta and World Resources Institute (CC BY 4.0)", "https://registry.opendata.aws/dataforgood-fb-forests/"],
  ["Contains modified Copernicus Sentinel data 2026", "https://sentinels.copernicus.eu/"],
];
