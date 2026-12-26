export const API = process.env.NEXT_PUBLIC_API ?? "http://127.0.0.1:8210";
export const AUTHOR = "Sayantan Sheet";
export const GITHUB = "https://github.com/SayantanSheet";

/** Questions for the sample file (samples/cafe_sales.csv). */
export const SAMPLE_QUESTIONS = [
  { lang: "en", name: "English", text: "How did revenue develop month by month in 2025?" },
  { lang: "hi", name: "हिन्दी", text: "हर शहर की कुल बिक्री कितनी है?" },
  { lang: "bn", name: "বাংলা", text: "২০২৫ সালে কোন ক্যাটাগরিতে সবচেয়ে বেশি লাভ হয়েছে?" },
];
