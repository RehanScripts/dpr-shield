import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

// Hindi and Assamese cover the interface. Findings and quotes stay in the language they were written in.
const en = {
  register: 'Register', schemes: 'Schemes', guard: 'AI guard', signOut: 'Sign out', signIn: 'Sign in', email: 'Email', password: 'Password', language: 'Language',
  upload: 'Upload DPRs', uploadHint: 'Drop PDF, DOCX or TXT files here, or choose them from your computer.', choose: 'Choose files',
  document: 'Document', suggestion: 'Suggested next step', checklist: 'Checklist', contradictions: 'Contradictions', risk: 'Risk', decision: 'Decision', cost: 'Cost',
  summary: 'Summary', site: 'Site', ask: 'Ask', delete: 'Delete', retry: 'Try again', report: 'Download review note', csv: 'Download findings',
  return: 'Return for correction', clarify: 'Ask for clarification', ready: 'Ready for detailed appraisal', forward: 'Forward for appraisal',
  met: 'Met', partial: 'Partly met', missing: 'Missing', pass: 'Matches', fail: 'Problem', not_checked: 'Not checked',
  low: 'Low', medium: 'Medium', high: 'High', yes: 'Fits', possible: 'Possible', no: 'Does not fit',
  page: 'Page {{n}}', pageOf: 'Page {{n}} of {{total}}', previous: 'Previous page', next: 'Next page', close: 'Close',
  facts: 'Project facts', duration: 'Duration', agency: 'Implementing agency', beneficiaries: 'Beneficiaries', location: 'Location', notFound: 'Not found',
  yourDecision: 'Your decision', note: 'Reason', record: 'Record decision', whatIf: 'What if this were fixed?', askButton: 'Ask', question: 'Your question', all: 'All',
};
type Words = Record<keyof typeof en, string>;

const hi: Words = {
  register: 'रजिस्टर', schemes: 'योजनाएँ', guard: 'एआई जाँच', signOut: 'साइन आउट', signIn: 'साइन इन', email: 'ईमेल', password: 'पासवर्ड', language: 'भाषा',
  upload: 'डीपीआर अपलोड करें', uploadHint: 'PDF, DOCX या TXT फ़ाइलें यहाँ छोड़ें, या अपने कंप्यूटर से चुनें।', choose: 'फ़ाइलें चुनें',
  document: 'दस्तावेज़', suggestion: 'सुझाया गया अगला कदम', checklist: 'जाँच सूची', contradictions: 'विरोधाभास', risk: 'जोखिम', decision: 'निर्णय', cost: 'लागत',
  summary: 'सारांश', site: 'स्थल', ask: 'पूछें', delete: 'हटाएँ', retry: 'फिर से प्रयास करें', report: 'समीक्षा नोट डाउनलोड करें', csv: 'निष्कर्ष डाउनलोड करें',
  return: 'सुधार के लिए लौटाएँ', clarify: 'स्पष्टीकरण माँगें', ready: 'विस्तृत मूल्यांकन के लिए तैयार', forward: 'मूल्यांकन के लिए आगे भेजें',
  met: 'पूरा', partial: 'आंशिक', missing: 'अनुपस्थित', pass: 'मेल खाता है', fail: 'समस्या', not_checked: 'जाँच नहीं हुई',
  low: 'कम', medium: 'मध्यम', high: 'अधिक', yes: 'उपयुक्त', possible: 'संभव', no: 'उपयुक्त नहीं',
  page: 'पृष्ठ {{n}}', pageOf: 'पृष्ठ {{n}} / {{total}}', previous: 'पिछला पृष्ठ', next: 'अगला पृष्ठ', close: 'बंद करें',
  facts: 'परियोजना के तथ्य', duration: 'अवधि', agency: 'कार्यान्वयन एजेंसी', beneficiaries: 'लाभार्थी', location: 'स्थान', notFound: 'नहीं मिला',
  yourDecision: 'आपका निर्णय', note: 'कारण', record: 'निर्णय दर्ज करें', whatIf: 'यदि इसे ठीक कर दिया जाए?', askButton: 'पूछें', question: 'आपका प्रश्न', all: 'सभी',
};

const as: Words = {
  register: 'পঞ্জী', schemes: 'আঁচনিসমূহ', guard: 'AI পৰীক্ষা', signOut: 'লগ আউট', signIn: 'লগ ইন', email: 'ইমেইল', password: 'পাছৱৰ্ড', language: 'ভাষা',
  upload: 'DPR আপলোড কৰক', uploadHint: 'PDF, DOCX বা TXT ফাইল ইয়াত এৰি দিয়ক, বা আপোনাৰ কম্পিউটাৰৰ পৰা বাছনি কৰক।', choose: 'ফাইল বাছনি কৰক',
  document: 'নথি', suggestion: 'পৰামৰ্শ দিয়া পৰৱৰ্তী পদক্ষেপ', checklist: 'পৰীক্ষা তালিকা', contradictions: 'বিৰোধ', risk: 'বিপদাশংকা', decision: 'সিদ্ধান্ত', cost: 'ব্যয়',
  summary: 'সাৰাংশ', site: 'স্থান', ask: 'সোধক', delete: 'মচি পেলাওক', retry: 'পুনৰ চেষ্টা কৰক', report: 'পৰ্যালোচনা টোকা ডাউনলোড', csv: 'ফলাফল ডাউনলোড',
  return: 'সংশোধনৰ বাবে ঘূৰাই দিয়ক', clarify: 'স্পষ্টীকৰণ বিচাৰক', ready: 'বিতং মূল্যায়নৰ বাবে সাজু', forward: 'মূল্যায়নৰ বাবে আগবঢ়াওক',
  met: 'পূৰণ হৈছে', partial: 'আংশিক', missing: 'নাই', pass: 'মিলে', fail: 'সমস্যা', not_checked: 'পৰীক্ষা হোৱা নাই',
  low: 'কম', medium: 'মধ্যম', high: 'উচ্চ', yes: 'উপযুক্ত', possible: 'সম্ভৱ', no: 'উপযুক্ত নহয়',
  page: 'পৃষ্ঠা {{n}}', pageOf: 'পৃষ্ঠা {{n}} / {{total}}', previous: 'আগৰ পৃষ্ঠা', next: 'পৰৱৰ্তী পৃষ্ঠা', close: 'বন্ধ কৰক',
  facts: 'প্ৰকল্পৰ তথ্য', duration: 'সময়সীমা', agency: 'ৰূপায়ণকাৰী সংস্থা', beneficiaries: 'হিতাধিকাৰী', location: 'অৱস্থান', notFound: 'পোৱা নগ’ল',
  yourDecision: 'আপোনাৰ সিদ্ধান্ত', note: 'কাৰণ', record: 'সিদ্ধান্ত লিপিবদ্ধ কৰক', whatIf: 'যদি এইটো শুধৰোৱা হয়?', askButton: 'সোধক', question: 'আপোনাৰ প্ৰশ্ন', all: 'সকলো',
};

const saved = localStorage.getItem('dpr-shield-lang') ?? 'en';
i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, hi: { translation: hi }, as: { translation: as } },
  lng: ['en', 'hi', 'as'].includes(saved) ? saved : 'en', fallbackLng: 'en', interpolation: { escapeValue: false },
});
const apply = (l: string) => { document.documentElement.lang = l; localStorage.setItem('dpr-shield-lang', l); };
i18n.on('languageChanged', apply);
apply(i18n.language);
export default i18n;
