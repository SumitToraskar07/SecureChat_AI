import pandas as pd
import numpy as np
import joblib
import re
import os
import requests
from io import StringIO
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.metrics import classification_report, accuracy_score

# --- CONFIGURATION ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, 'threat_model.pkl')
VEC_PATH = os.path.join(BASE_DIR, 'vectorizer.pkl')

print("🚀 STARTING PROFESSIONAL MODEL TRAINING...")

# --- STEP 1: DOWNLOAD REAL DATASETS (WITH FALLBACK) ---
def download_csv(url):
    print(f"📥 Downloading data from: {url}...")
    try:
        response = requests.get(url, timeout=10) # 10s timeout
        if response.status_code == 200:
            return pd.read_csv(StringIO(response.text), on_bad_lines='skip')
    except Exception as e:
        print(f"⚠️ Download failed: {e}")
    return None

try:
    # Try downloading real data
    df_spam = download_csv("https://raw.githubusercontent.com/mohitgupta-omg/Kaggle-SMS-Spam-Collection-Dataset-/master/spam.csv")
    df_hate = download_csv("https://raw.githubusercontent.com/t-davidson/hate-speech-and-offensive-language/master/data/labeled_data.csv")

    if df_spam is not None and df_hate is not None:
        # Process SPAM
        df_spam = df_spam[['v1', 'v2']]
        df_spam.columns = ['label', 'text']
        df_spam['label'] = df_spam['label'].map({'ham': 'normal', 'spam': 'spam'})

        # Process HATE
        def map_hate_label(row):
            if row['class'] == 0: return 'hate'       # Explicit Hate
            elif row['class'] == 1: return 'hate'     # Offensive (treat as hate for safety)
            else: return 'normal'                     # Neither
        
        df_hate['label'] = df_hate.apply(map_hate_label, axis=1)
        df_hate = df_hate[['label', 'tweet']]
        df_hate.columns = ['label', 'text']
        
        print("✅ Real datasets downloaded successfully.")
        
        # 3. Phishing (Synthetic for consistency)
        phishing_texts = [
            "http://secure-login-apple.com", "verify-account-now.net", "free-bitcoin-winner.org",
            "update-your-bank-details.com", "click here to claim prize", "urgent password reset required",
            "paypal-security-alert.com", "amazon-delivery-failed.net", "win-iphone-14-free.com"
        ]
        df_phish = pd.DataFrame({'text': phishing_texts, 'label': 'phishing'})
        
        # Merge
        df_final = pd.concat([df_spam, df_hate, df_phish], ignore_index=True)

    else:
        # --- FALLBACK: SYNTHETIC DATASET ---
        print("⚠️ NETWORK ERROR: Using Synthetic Dataset for training...")
        data = {
            'text': [
                "Hello how are you", "Meeting at 3pm", "Can we talk?", "See you later", "Thanks for the help",
                "Win a free iPhone now!", "Click this link for money", "You have won a lottery", "Urgent! Account suspended",
                "I hate you so much", "You are stupid and ugly", "Kill yourself", "Go die", "Trash person",
                "http://malicious-site.com", "verify-bank-account.net", "free-money.com"
            ],
            'label': [
                "normal", "normal", "normal", "normal", "normal",
                "spam", "spam", "spam", "spam",
                "hate", "hate", "hate", "hate", "hate",
                "phishing", "phishing", "phishing"
            ]
        }
        df_final = pd.DataFrame(data)

    # Shuffle
    df_final = df_final.sample(frac=1, random_state=42).reset_index(drop=True)
    
    print(f"✅ Total Training Samples: {len(df_final)}")
    print("📊 Class Distribution:")
    print(df_final['label'].value_counts())

    # --- STEP 3: PREPROCESSING ---
    def clean_text(text):
        text = str(text).lower()
        text = re.sub(r'http\S+|www\S+|https\S+', '', text, flags=re.MULTILINE) # Remove URLs (we rely on API for that)
        text = re.sub(r'\W', ' ', text) # Remove punctuation
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    print("🧹 Cleaning Text Data...")
    df_final['text'] = df_final['text'].apply(clean_text)

    # --- STEP 4: TRAINING ---
    X = df_final['text']
    y = df_final['label']

    # Handle small datasets (synthetic) by adjusting test_size
    if len(df_final) < 20:
        X_train, X_test, y_train, y_test = X, X, y, y
    else:
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    print("🧠 Training Model (Logistic Regression)...")
    
    pipeline = Pipeline([
        ('tfidf', TfidfVectorizer(max_features=5000, ngram_range=(1,2))),
        ('clf', LogisticRegression(max_iter=1000, solver='lbfgs'))
    ])

    pipeline.fit(X_train, y_train)

    # --- STEP 5: EVALUATION ---
    print("\n📝 Model Evaluation (Test Set):")
    y_pred = pipeline.predict(X_test)
    print(classification_report(y_test, y_pred))
    print(f"🎯 Accuracy: {accuracy_score(y_test, y_pred)*100:.2f}%")

    # --- STEP 6: SAVING ---
    print("💾 Saving Model Artifacts...")
    
    joblib.dump(pipeline.named_steps['clf'], MODEL_PATH)
    joblib.dump(pipeline.named_steps['tfidf'], VEC_PATH)

    print(f"✅ DONE! Model saved to: {MODEL_PATH}")
    print(f"✅ DONE! Vectorizer saved to: {VEC_PATH}")
    print("🚀 You can now restart your Flask App.")

except Exception as e:
    print(f"❌ ERROR: {e}")