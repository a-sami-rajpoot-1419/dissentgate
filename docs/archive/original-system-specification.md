> The project's former name has been replaced with DissentGate throughout this archived file.

> **Archived.** Early design notes, kept for history. Figures here are targets or illustrations, not measurements.

# 📘 **DissentGate: Complete System Specification Document**

## **Version 1.0 - Detailed Technical Blueprint**

---

# 🎯 **Table of Contents**

1. [Project Overview](#1-project-overview)
2. [System Architecture](#2-system-architecture)
3. [Data Pipeline & Preprocessing](#3-data-pipeline--preprocessing)
4. [Model Training & Configuration](#4-model-training--configuration)
5. [Consensus Protocol (RWPV)](#5-consensus-protocol-rwpv)
6. [Backend Architecture](#6-backend-architecture)
7. [Frontend Design System](#7-frontend-design-system)
8. [Evaluation & Metrics](#8-evaluation--metrics)
9. [Deployment & Infrastructure](#9-deployment--infrastructure)
10. [Implementation Timeline](#10-implementation-timeline)

---

# 1. Project Overview

## 1.1 Mission Statement

**DissentGate** is a multi-agent AI consensus system that achieves higher reliability than single-model predictions through Reputation-Weighted Proposer-Voter (RWPV) protocol—a custom consensus mechanism designed specifically for machine learning models.

## 1.2 Core Value Proposition

```
Single Model Accuracy:     75-85%
DissentGate Consensus:    92-97%
Hallucination Reduction:   80%+
Explainability:            Full reasoning chains logged
```

## 1.3 Target Audience

- **Primary**: Technical recruiters, ML researchers, senior engineers
- **Secondary**: Product managers evaluating AI reliability solutions
- **Tertiary**: Academic reviewers for thesis/publication

---

# 2. System Architecture

## 2.1 High-Level Architecture Diagram

```
┌────────────────────────────────────────────────────────────────┐
│                        USER INTERFACE                          │
│  (Next.js 14 + React + TailwindCSS + shadcn/ui)               │
└────────────────┬───────────────────────────────────────────────┘
                 │
                 ↓
┌────────────────────────────────────────────────────────────────┐
│                      API GATEWAY                                │
│              (FastAPI + Pydantic Validation)                    │
└────────────┬──────────────────────────┬────────────────────────┘
             │                          │
             ↓                          ↓
┌────────────────────────┐   ┌──────────────────────────────────┐
│   CONSENSUS ENGINE     │   │    DELIBERATION MANAGER          │
│   (RWPV Protocol)      │   │   (Multi-Round Voting)           │
└────────┬───────────────┘   └──────────┬───────────────────────┘
         │                              │
         ↓                              ↓
┌────────────────────────────────────────────────────────────────┐
│                      MODEL POOL                                 │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐         │
│  │ Naive    │ │   SVM    │ │  Random  │ │ Logistic │         │
│  │ Bayes    │ │          │ │  Forest  │ │Regression│         │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘         │
└────────────┬───────────────────────────────────────────────────┘
             │
             ↓
┌────────────────────────────────────────────────────────────────┐
│                  REPUTATION DATABASE                            │
│        (PostgreSQL - Agent Weights, Vote History)              │
└────────────────────────────────────────────────────────────────┘
             │
             ↓
┌────────────────────────────────────────────────────────────────┐
│              LOGGING & ANALYTICS LAYER                          │
│    (ClickHouse for timeseries, S3 for raw logs)                │
└────────────────────────────────────────────────────────────────┘
```

## 2.2 Component Breakdown

### 2.2.1 Model Pool (The Agents)

| Agent ID | Model Type | Role | Training Time | Inference Speed |
|----------|-----------|------|---------------|-----------------|
| `agent_nb` | Naive Bayes | Probabilistic baseline | ~10ms | ~2ms |
| `agent_svm` | Support Vector Machine | Geometric boundary | ~500ms | ~5ms |
| `agent_rf` | Random Forest (100 trees) | Ensemble voter | ~2s | ~15ms |
| `agent_lr` | Logistic Regression | Linear baseline | ~100ms | ~3ms |

**Why These Models?**

- **Diversity**: Each uses fundamentally different mathematical approaches
- **Speed**: Fast enough for real-time consensus (<100ms total)
- **Interpretability**: Classic ML models have explainable decision boundaries
- **Baseline**: Establishes proof-of-concept before scaling to LLMs

### 2.2.2 Consensus Engine

**File**: `consensus_engine.py`

**Core Functions**:
```python
class RWPVConsensus:
    def collect_votes(problem_id) → List[Vote]
    def calculate_weighted_consensus() → ConsensusResult
    def update_reputations(ground_truth) → None
    def detect_Byzantine_agents() → List[AgentID]
```

---

# 3. Data Pipeline & Preprocessing

## 3.1 Dataset Specification

**Primary Dataset**: SMS Spam Collection v.1  
**Source**: UCI Machine Learning Repository  
**Size**: 5,574 messages  
**Split**: 80% train (4,459) / 10% validation (557) / 10% test (558)

### 3.1.1 Data Structure

```python
# Raw format
{
    "label": "spam" | "ham",
    "text": "Free entry in 2 a wkly comp to win FA Cup..."
}

# Processed format (after pipeline)
{
    "id": "msg_0001",
    "label": 1,  # 1=spam, 0=ham
    "text_raw": "original message",
    "text_clean": "preprocessed tokens",
    "features": {
        "tfidf_vector": np.array([...]),  # 1000-dim
        "char_count": 160,
        "word_count": 28,
        "url_count": 1,
        "special_char_ratio": 0.15
    }
}
```

## 3.2 Preprocessing Pipeline

**File**: `data_preprocessing.py`

### Pipeline Steps:

```python
class DataPreprocessor:
    def __init__(self):
        self.vectorizer = TfidfVectorizer(
            max_features=1000,
            ngram_range=(1, 2),
            stop_words='english'
        )
    
    def preprocess(self, text: str) → Dict:
        # Step 1: Lowercase
        text = text.lower()
        
        # Step 2: Remove URLs
        text = re.sub(r'http\S+|www\S+', '', text)
        
        # Step 3: Remove special chars (keep alphanumeric + spaces)
        text = re.sub(r'[^a-z0-9\s]', '', text)
        
        # Step 4: Remove extra whitespace
        text = ' '.join(text.split())
        
        # Step 5: Extract features
        features = {
            'char_count': len(text),
            'word_count': len(text.split()),
            'url_count': text_raw.count('http'),
            'special_char_ratio': self._calc_special_ratio(text_raw)
        }
        
        return {
            'text_clean': text,
            'features': features
        }
    
    def fit_transform(self, corpus: List[str]) → np.ndarray:
        return self.vectorizer.fit_transform(corpus).toarray()
```

### 3.2.1 Feature Engineering

**TF-IDF Vectorization**:
- **Vocabulary size**: 1,000 most important words
- **N-grams**: Unigrams + bigrams (captures "free money" vs "free")
- **Output**: 1,000-dimensional sparse vector per message

**Additional Features** (4 dimensions):
```python
engineered_features = [
    char_count,           # Spam tends to be longer
    word_count,           # Normalized density
    url_count,            # Spam often has links
    special_char_ratio    # !!! and $$$ are spam indicators
]

final_feature_vector = np.concatenate([
    tfidf_vector,        # 1000-dim
    engineered_features  # 4-dim
])  # Total: 1004 dimensions
```

## 3.3 Data Loading & Caching

**File**: `data_loader.py`

```python
class DataLoader:
    def __init__(self, cache_dir="./cache"):
        self.cache_dir = cache_dir
        self.preprocessor = DataPreprocessor()
    
    def load_and_cache(self):
        cache_path = f"{self.cache_dir}/processed_data.pkl"
        
        if os.path.exists(cache_path):
            print("Loading from cache...")
            return pickle.load(open(cache_path, 'rb'))
        
        print("Processing raw data...")
        raw_df = pd.read_csv('spam.csv', encoding='latin-1')
        
        # Preprocess
        raw_df['text_clean'] = raw_df['text'].apply(
            self.preprocessor.preprocess
        )
        
        # Vectorize
        X = self.preprocessor.fit_transform(raw_df['text_clean'])
        y = (raw_df['label'] == 'spam').astype(int)
        
        # Split
        X_train, X_temp, y_train, y_temp = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y
        )
        X_val, X_test, y_val, y_test = train_test_split(
            X_temp, y_temp, test_size=0.5, random_state=42
        )
        
        data = {
            'X_train': X_train, 'y_train': y_train,
            'X_val': X_val, 'y_val': y_val,
            'X_test': X_test, 'y_test': y_test,
            'vectorizer': self.preprocessor.vectorizer
        }
        
        # Cache for future runs
        pickle.dump(data, open(cache_path, 'wb'))
        return data
```

---

# 4. Model Training & Configuration

## 4.1 Model Specifications

### 4.1.1 Naive Bayes (The Linguist)

**File**: `models/naive_bayes.py`

```python
from sklearn.naive_bayes import MultinomialNB

class NaiveBayesAgent:
    def __init__(self, agent_id="agent_nb"):
        self.agent_id = agent_id
        self.model = MultinomialNB(alpha=1.0)  # Laplace smoothing
        self.weight = 1.0  # Initial reputation
    
    def train(self, X_train, y_train):
        self.model.fit(X_train, y_train)
    
    def predict(self, X, return_confidence=True):
        prediction = self.model.predict(X)[0]
        
        if return_confidence:
            # Get probability scores
            proba = self.model.predict_proba(X)[0]
            confidence = float(proba[prediction])
            
            return {
                'agent_id': self.agent_id,
                'prediction': int(prediction),
                'confidence': confidence,
                'reasoning': self._generate_reasoning(X, prediction, proba)
            }
        
        return int(prediction)
    
    def _generate_reasoning(self, X, prediction, proba):
        # Extract top features influencing decision
        feature_log_prob = self.model.feature_log_prob_
        top_spam_features = np.argsort(feature_log_prob[1])[-5:]
        top_ham_features = np.argsort(feature_log_prob[0])[-5:]
        
        return {
            'decision': 'spam' if prediction == 1 else 'ham',
            'confidence': f"{proba[prediction]*100:.1f}%",
            'key_spam_indicators': top_spam_features.tolist(),
            'key_ham_indicators': top_ham_features.tolist()
        }
```

**Hyperparameters**:
- `alpha=1.0` - Laplace smoothing to handle unseen words

### 4.1.2 Support Vector Machine (The Boundary Guard)

**File**: `models/svm.py`

```python
from sklearn.svm import SVC

class SVMAgent:
    def __init__(self, agent_id="agent_svm"):
        self.agent_id = agent_id
        self.model = SVC(
            kernel='rbf',
            C=1.0,
            gamma='scale',
            probability=True  # Enable probability estimates
        )
        self.weight = 1.0
    
    def train(self, X_train, y_train):
        self.model.fit(X_train, y_train)
    
    def predict(self, X, return_confidence=True):
        prediction = self.model.predict(X)[0]
        
        if return_confidence:
            proba = self.model.predict_proba(X)[0]
            confidence = float(proba[prediction])
            
            # Calculate distance to decision boundary
            decision_function = self.model.decision_function(X)[0]
            
            return {
                'agent_id': self.agent_id,
                'prediction': int(prediction),
                'confidence': confidence,
                'reasoning': {
                    'decision': 'spam' if prediction == 1 else 'ham',
                    'confidence': f"{confidence*100:.1f}%",
                    'distance_to_boundary': float(abs(decision_function)),
                    'certainty_level': 'high' if abs(decision_function) > 1.0 else 'low'
                }
            }
        
        return int(prediction)
```

**Hyperparameters**:
- `kernel='rbf'` - Radial basis function (non-linear boundary)
- `C=1.0` - Regularization strength
- `gamma='scale'` - Kernel coefficient (auto-calculated)

### 4.1.3 Random Forest (The Democrat)

**File**: `models/random_forest.py`

```python
from sklearn.ensemble import RandomForestClassifier

class RandomForestAgent:
    def __init__(self, agent_id="agent_rf"):
        self.agent_id = agent_id
        self.model = RandomForestClassifier(
            n_estimators=100,
            max_depth=20,
            min_samples_split=5,
            random_state=42
        )
        self.weight = 1.0
    
    def train(self, X_train, y_train):
        self.model.fit(X_train, y_train)
    
    def predict(self, X, return_confidence=True):
        prediction = self.model.predict(X)[0]
        
        if return_confidence:
            proba = self.model.predict_proba(X)[0]
            confidence = float(proba[prediction])
            
            # Get feature importances
            feature_importance = self.model.feature_importances_
            
            return {
                'agent_id': self.agent_id,
                'prediction': int(prediction),
                'confidence': confidence,
                'reasoning': {
                    'decision': 'spam' if prediction == 1 else 'ham',
                    'confidence': f"{confidence*100:.1f}%",
                    'trees_agreeing': int(proba[prediction] * 100),
                    'top_features': np.argsort(feature_importance)[-5:].tolist()
                }
            }
        
        return int(prediction)
```

**Hyperparameters**:
- `n_estimators=100` - Number of decision trees
- `max_depth=20` - Prevent overfitting
- `min_samples_split=5` - Minimum samples to split a node

### 4.1.4 Logistic Regression (The Rationalist)

**File**: `models/logistic_regression.py`

```python
from sklearn.linear_model import LogisticRegression

class LogisticRegressionAgent:
    def __init__(self, agent_id="agent_lr"):
        self.agent_id = agent_id
        self.model = LogisticRegression(
            C=1.0,
            max_iter=1000,
            solver='lbfgs'
        )
        self.weight = 1.0
    
    def train(self, X_train, y_train):
        self.model.fit(X_train, y_train)
    
    def predict(self, X, return_confidence=True):
        prediction = self.model.predict(X)[0]
        
        if return_confidence:
            proba = self.model.predict_proba(X)[0]
            confidence = float(proba[prediction])
            
            # Get coefficients (feature weights)
            coefficients = self.model.coef_[0]
            
            return {
                'agent_id': self.agent_id,
                'prediction': int(prediction),
                'confidence': confidence,
                'reasoning': {
                    'decision': 'spam' if prediction == 1 else 'ham',
                    'confidence': f"{confidence*100:.1f}%",
                    'top_positive_features': np.argsort(coefficients)[-5:].tolist(),
                    'top_negative_features': np.argsort(coefficients)[:5].tolist()
                }
            }
        
        return int(prediction)
```

**Hyperparameters**:
- `C=1.0` - Inverse regularization strength
- `solver='lbfgs'` - Optimization algorithm

## 4.2 Training Pipeline

**File**: `train_models.py`

```python
class ModelTrainer:
    def __init__(self):
        self.agents = {
            'naive_bayes': NaiveBayesAgent(),
            'svm': SVMAgent(),
            'random_forest': RandomForestAgent(),
            'logistic_regression': LogisticRegressionAgent()
        }
    
    def train_all(self, data):
        print("=" * 60)
        print("TRAINING ALL AGENTS")
        print("=" * 60)
        
        results = {}
        
        for name, agent in self.agents.items():
            print(f"\nTraining {name}...")
            start_time = time.time()
            
            agent.train(data['X_train'], data['y_train'])
            
            # Validate
            val_predictions = []
            for i in range(len(data['X_val'])):
                pred = agent.predict(
                    data['X_val'][i].reshape(1, -1),
                    return_confidence=False
                )
                val_predictions.append(pred)
            
            val_accuracy = accuracy_score(data['y_val'], val_predictions)
            train_time = time.time() - start_time
            
            results[name] = {
                'agent': agent,
                'val_accuracy': val_accuracy,
                'train_time': train_time
            }
            
            print(f"  Validation Accuracy: {val_accuracy*100:.2f}%")
            print(f"  Training Time: {train_time:.2f}s")
        
        return results
```

---

# 5. Consensus Protocol (RWPV)

## 5.1 Protocol Overview

**Reputation-Weighted Proposer-Voter (RWPV)** operates in 4 phases:

```
Phase 1: Proposal Collection
Phase 2: Weighted Aggregation
Phase 3: Consensus Decision
Phase 4: Reputation Update
```

## 5.2 Detailed Implementation

**File**: `consensus_protocol.py`

```python
class RWPVProtocol:
    def __init__(self, agents, threshold=0.5):
        self.agents = agents
        self.threshold = threshold
        self.history = []
        
    def reach_consensus(self, X, problem_id, ground_truth=None):
        """
        Main consensus loop
        
        Args:
            X: Feature vector for the problem
            problem_id: Unique identifier
            ground_truth: Actual label (for weight updates)
        
        Returns:
            ConsensusResult object
        """
        # Phase 1: Collect votes
        votes = self._collect_votes(X, problem_id)
        
        # Phase 2: Calculate weighted consensus
        consensus_result = self._weighted_consensus(votes)
        
        # Phase 3: Update reputations (if ground truth available)
        if ground_truth is not None:
            self._update_reputations(votes, consensus_result, ground_truth)
        
        # Log for analysis
        self._log_round(problem_id, votes, consensus_result, ground_truth)
        
        return consensus_result
    
    def _collect_votes(self, X, problem_id):
        """Phase 1: Each agent submits prediction + confidence"""
        votes = []
        
        for agent_id, agent in self.agents.items():
            vote = agent.predict(X.reshape(1, -1), return_confidence=True)
            vote['weight'] = agent.weight
            vote['timestamp'] = time.time()
            votes.append(vote)
        
        return votes
    
    def _weighted_consensus(self, votes):
        """Phase 2: Aggregate votes using reputation weights"""
        
        # Calculate weighted scores for each class
        weighted_spam_score = 0.0
        weighted_ham_score = 0.0
        total_weight = 0.0
        
        for vote in votes:
            weight = vote['weight']
            confidence = vote['confidence']
            prediction = vote['prediction']
            
            # Multiply confidence by weight
            effective_vote = weight * confidence
            
            if prediction == 1:  # Spam
                weighted_spam_score += effective_vote
            else:  # Ham
                weighted_ham_score += effective_vote
            
            total_weight += weight
        
        # Normalize
        spam_probability = weighted_spam_score / total_weight
        ham_probability = weighted_ham_score / total_weight
        
        # Final decision
        if spam_probability > self.threshold:
            consensus_decision = 1
            consensus_confidence = spam_probability
        else:
            consensus_decision = 0
            consensus_confidence = ham_probability
        
        return ConsensusResult(
            decision=consensus_decision,
            confidence=consensus_confidence,
            spam_score=spam_probability,
            ham_score=ham_probability,
            votes=votes,
            total_weight=total_weight
        )
    
    def _update_reputations(self, votes, consensus_result, ground_truth):
        """Phase 4: Reward/Slash based on correctness"""
        
        consensus_correct = (consensus_result.decision == ground_truth)
        
        for vote in votes:
            agent_id = vote['agent_id']
            agent = self.agents[agent_id]
            
            # Did this agent vote correctly?
            agent_correct = (vote['prediction'] == ground_truth)
            
            # Reputation update rules
            if consensus_correct and agent_correct:
                # Consensus was right, agent agreed → REWARD
                agent.weight *= 1.05  # +5%
                
            elif consensus_correct and not agent_correct:
                # Consensus was right, agent dissented → PENALTY
                agent.weight *= 0.90  # -10%
                
            elif not consensus_correct and agent_correct:
                # Consensus was wrong, agent was right → BIG REWARD
                agent.weight *= 1.15  # +15% (correct minority)
                
            else:
                # Consensus was wrong, agent also wrong → SLASH
                agent.weight *= 0.85  # -15%
            
            # Bounds: Keep weight between 0.1 and 5.0
            agent.weight = np.clip(agent.weight, 0.1, 5.0)
    
    def _log_round(self, problem_id, votes, result, ground_truth):
        """Store full deliberation trace"""
        log_entry = {
            'problem_id': problem_id,
            'timestamp': datetime.now().isoformat(),
            'votes': votes,
            'consensus': {
                'decision': result.decision,
                'confidence': result.confidence,
                'spam_score': result.spam_score,
                'ham_score': result.ham_score
            },
            'ground_truth': ground_truth,
            'correct': result.decision == ground_truth if ground_truth else None,
            'agent_weights_after': {
                agent_id: agent.weight 
                for agent_id, agent in self.agents.items()
            }
        }
        
        self.history.append(log_entry)

class ConsensusResult:
    def __init__(self, decision, confidence, spam_score, ham_score, votes, total_weight):
        self.decision = decision
        self.confidence = confidence
        self.spam_score = spam_score
        self.ham_score = ham_score
        self.votes = votes
        self.total_weight = total_weight
    
    def to_dict(self):
        return {
            'decision': 'spam' if self.decision == 1 else 'ham',
            'confidence': f"{self.confidence*100:.2f}%",
            'spam_probability': f"{self.spam_score*100:.2f}%",
            'ham_probability': f"{self.ham_score*100:.2f}%",
            'participating_agents': len(self.votes),
            'total_weight': self.total_weight
        }
```

## 5.3 Weight Update Mathematics

### 5.3.1 Reward/Penalty Matrix

| Consensus | Agent Vote | Weight Change | Multiplier | Reasoning |
|-----------|-----------|---------------|------------|-----------|
| ✅ Correct | ✅ Correct | +5% | 1.05 | Standard reward |
| ✅ Correct | ❌ Wrong | -10% | 0.90 | Penalty for dissent |
| ❌ Wrong | ✅ Correct | +15% | 1.15 | **Big reward for correct minority** |
| ❌ Wrong | ❌ Wrong | -15% | 0.85 | Strong penalty |

### 5.3.2 Weight Evolution Formula

```python
# Initial weight
w₀ = 1.0

# After n rounds
w_n = w₀ * ∏(multiplier_i) for i in range(n)

# Clamped to [0.1, 5.0]
w_final = clip(w_n, min=0.1, max=5.0)
```

**Example Evolution:**

```
Round 1: Correct vote, consensus correct   → w = 1.0 * 1.05 = 1.05
Round 2: Wrong vote, consensus correct     → w = 1.05 * 0.90 = 0.945
Round 3: Correct vote, consensus wrong     → w = 0.945 * 1.15 = 1.087
Round 4: Correct vote, consensus correct   → w = 1.087 * 1.05 = 1.141
```

---

# 6. Backend Architecture

## 6.1 Technology Stack

```yaml
Language: Python 3.11+
Framework: FastAPI 0.109+
Database: PostgreSQL 15 (via Supabase)
Cache: Redis 7.0 (Upstash free tier)
Task Queue: Celery (for batch experiments)
Logging: ClickHouse (timeseries) + S3 (raw logs)
```

## 6.2 API Specification

**File**: `api/main.py`

```python
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Dict
import uvicorn

app = FastAPI(
    title="DissentGate API",
    version="1.0.0",
    description="Multi-Agent AI Consensus System"
)

# ===== REQUEST/RESPONSE MODELS =====

class PredictionRequest(BaseModel):
    text: str
    include_reasoning: bool = True

class Vote(BaseModel):
    agent_id: str
    prediction: str
    confidence: float
    reasoning: Dict

class ConsensusResponse(BaseModel):
    problem_id: str
    consensus_decision: str
    consensus_confidence: float
    votes: List[Vote]
    agent_weights: Dict[str, float]
    processing_time_ms: float

class ExperimentRequest(BaseModel):
    num_rounds: int
    dataset: str = "test"

# ===== ENDPOINTS =====

@app.post("/api/v1/predict", response_model=ConsensusResponse)
async def predict_message(request: PredictionRequest):
    """
    Main prediction endpoint
    
    Accepts a text message and returns consensus classification
    """
    try:
        start_time = time.time()
        
        # Preprocess text
        preprocessor = DataPreprocessor()
        processed = preprocessor.preprocess(request.text)
        X = preprocessor.vectorizer.transform([processed['text_clean']])
        
        # Run consensus
        problem_id = str(uuid.uuid4())
        result = consensus_engine.reach_consensus(X, problem_id)
        
        processing_time = (time.time() - start_time) * 1000
        
        return ConsensusResponse(
            problem_id=problem_id,
            consensus_decision='spam' if result.decision == 1 else 'ham',
            consensus_confidence=result.confidence,
            votes=[Vote(**vote) for vote in result.votes],
            agent_weights={
                agent_id: agent.weight 
                for agent_id, agent in consensus_engine.agents.items()
            },
            processing_time_ms=processing_time
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/v1/experiment/run")
async def run_experiment(request: ExperimentRequest):
    """
    Run batch experiment on test set
    
    Processes N rounds and returns aggregate statistics
    """
    # Load test data
    data = DataLoader().load_and_cache()
    
    if request.dataset == "test":
        X, y = data['X_test'], data['y_test']
    elif request.dataset == "validation":
        X, y = data['X_val'], data['y_val']
    
    # Run experiment
    results = []
    for i in range(min(request.num_rounds, len(X))):
        result = consensus_engine.reach_consensus(
            X[i], 
            f"exp_{i}", 
            ground_truth=y[i]
        )
        results.append(result)
    
    # Calculate metrics
    accuracy = sum(r.decision == y[i] for i, r in enumerate(results)) / len(results)
    
    return {
        'experiment_id': str(uuid.uuid4()),
        'rounds_completed': len(results),
        'consensus_accuracy': accuracy,
        'individual_accuracies': {
            agent_id: calculate_individual_accuracy(agent, X, y)
            for agent_id, agent in consensus_engine.agents.items()
        },
        'final_weights': {
            agent_id: agent.weight
            for agent_id, agent in consensus_engine.agents.items()
        }
    }

@app.get("/api/v1/logs/{problem_id}")
async def get_deliberation_log(problem_id: str):
    """Retrieve full deliberation trace for a specific problem"""
    log = next(
        (entry for entry in consensus_engine.history if entry['problem_id'] == problem_id),
        None
    )
    
    if not log:
        raise HTTPException(status_code=404, detail="Problem not found")
    
    return log

@app.get("/api/v1/metrics/summary")
async def get_metrics_summary():
    """Get system-wide performance metrics"""
    return {
        'total_predictions': len(consensus_engine.history),
        'consensus_accuracy': calculate_overall_accuracy(),
        'average_confidence': calculate_avg_confidence(),
        'agent_performance': get_agent_performance_stats()
    }

@app.get("/api/v1/health")
async def health_check():
    """Health check endpoint"""
    return {
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'agents_loaded': len(consensus_engine.agents)
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

## 6.3 Database Schema

**PostgreSQL Tables**:

```sql
-- Agents table
CREATE TABLE agents (
    agent_id VARCHAR(50) PRIMARY KEY,
    model_type VARCHAR(50) NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    current_weight FLOAT DEFAULT 1.0,
    total_votes INT DEFAULT 0,
    correct_votes INT DEFAULT 0
);

-- Problems table
CREATE TABLE problems (
    problem_id UUID PRIMARY KEY,
    text_raw TEXT,
    text_clean TEXT,
    ground_truth INT,
    consensus_decision INT,
    consensus_confidence FLOAT,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Votes table
CREATE TABLE votes (
    vote_id SERIAL PRIMARY KEY,
    problem_id UUID REFERENCES problems(problem_id),
    agent_id VARCHAR(50) REFERENCES agents(agent_id),
    prediction INT,
    confidence FLOAT,
    reasoning JSONB,
    weight_at_time FLOAT,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Experiments table
CREATE TABLE experiments (
    experiment_id UUID PRIMARY KEY,
    num_rounds INT,
    dataset VARCHAR(20),
    consensus_accuracy FLOAT,
    created_at TIMESTAMP DEFAULT NOW(),
    metadata JSONB
);

-- Indexes
CREATE INDEX idx_problems_created ON problems(created_at DESC);
CREATE INDEX idx_votes_problem ON votes(problem_id);
CREATE INDEX idx_votes_agent ON votes(agent_id);
```

---

# 7. Frontend Design System

## 7.1 Technology Stack

```yaml
Framework: Next.js 14 (App Router)
UI Library: React 18
Styling: TailwindCSS 3.4
Components: shadcn/ui (Radix primitives)
Charts: Recharts + D3.js
Animations: Framer Motion
State: Zustand
API Client: TanStack Query (React Query)
```

## 7.2 Design System

### 7.2.1 Color Palette

**Theme: "Cyber Consensus"** - Dark futuristic with neon accents

```css
/* colors.css */
:root {
  /* Primary - Electric Blue */
  --primary-50: #E0F2FE;
  --primary-100: #BAE6FD;
  --primary-500: #0EA5E9;  /* Main */
  --primary-600: #0284C7;
  --primary-900: #0C4A6E;
  
  /* Secondary - Neon Purple */
  --secondary-500: #A855F7;
  --secondary-600: #9333EA;
  
  /* Success - Matrix Green */
  --success-500: #22C55E;
  --success-600: #16A34A;
  
  /* Danger - Alert Red */
  --danger-500: #EF4444;
  --danger-600: #DC2626;
  
  /* Neutral - Dark Mode */
  --bg-primary: #0A0E27;      /* Deep space blue */
  --bg-secondary: #131829;    /* Card background */
  --bg-tertiary: #1E2337;     /* Hover states */
  
  --text-primary: #F8FAFC;    /* White */
  --text-secondary: #94A3B8;  /* Gray */
  --text-muted: #64748B;      /* Muted gray */
  
  /* Accent - Glow effects */
  --glow-blue: rgba(14, 165, 233, 0.5);
  --glow-purple: rgba(168, 85, 247, 0.5);
}
```

### 7.2.2 Typography

```css
/* typography.css */
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

body {
  font-family: 'Inter', sans-serif;
  font-size: 16px;
  line-height: 1.6;
  color: var(--text-primary);
}

.font-mono {
  font-family: 'JetBrains Mono', monospace;
}

/* Headings */
h1 { font-size: 3rem; font-weight: 700; line-height: 1.2; }
h2 { font-size: 2.25rem; font-weight: 600; }
h3 { font-size: 1.875rem; font-weight: 600; }
h4 { font-size: 1.5rem; font-weight: 600; }
```

### 7.2.3 Component Sizes

```css
/* Button Sizes */
.btn-sm  { padding: 8px 16px; font-size: 14px; border-radius: 6px; }
.btn-md  { padding: 12px 24px; font-size: 16px; border-radius: 8px; }
.btn-lg  { padding: 16px 32px; font-size: 18px; border-radius: 10px; }

/* Card Sizes */
.card-sm { padding: 16px; border-radius: 12px; }
.card-md { padding: 24px; border-radius: 16px; }
.card-lg { padding: 32px; border-radius: 20px; }

/* Input Sizes */
.input-md { height: 44px; padding: 0 16px; font-size: 16px; }
```

## 7.3 Page Structure

### 7.3.1 Homepage Layout

**File**: `app/page.tsx`

```tsx
// Single-page application with sections
export default function HomePage() {
  return (
    <div className="min-h-screen bg-bg-primary">
      {/* Navigation */}
      <Navigation />
      
      {/* Hero Section */}
      <HeroSection />
      
      {/* Live Demo Section */}
      <section id="demo">
        <LivePredictor />
      </section>
      
      {/* Metrics Dashboard */}
      <section id="metrics">
        <MetricsDashboard />
      </section>
      
      {/* How It Works */}
      <section id="how-it-works">
        <ProtocolExplainer />
      </section>
      
      {/* Logs Viewer */}
      <section id="logs">
        <DeliberationLogs />
      </section>
      
      {/* Documentation */}
      <section id="docs">
        <Documentation />
      </section>
      
      {/* Footer */}
      <Footer />
    </div>
  );
}
```

### 7.3.2 Navigation Component

**File**: `components/Navigation.tsx`

```tsx
'use client';

import { useState } from 'react';
import { motion } from 'framer-motion';

export default function Navigation() {
  const [activeSection, setActiveSection] = useState('hero');
  
  const navItems = [
    { id: 'demo', label: 'Live Demo' },
    { id: 'metrics', label: 'Metrics' },
    { id: 'how-it-works', label: 'Protocol' },
    { id: 'logs', label: 'Logs' },
    { id: 'docs', label: 'Docs' }
  ];
  
  return (
    <nav className="fixed top-0 w-full z-50 bg-bg-secondary/80 backdrop-blur-lg border-b border-white/10">
      <div className="max-w-7xl mx-auto px-6 py-4">
        <div className="flex items-center justify-between">
          {/* Logo */}
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 bg-gradient-to-br from-primary-500 to-secondary-500 rounded-lg flex items-center justify-center">
              <span className="text-white font-bold text-xl">S</span>
            </div>
            <h1 className="text-xl font-bold">
              DissentGate<span className="text-primary-500">-Net</span>
            </h1>
          </div>
          
          {/* Nav Links */}
          <ul className="flex space-x-8">
            {navItems.map(item => (
              <li key={item.id}>
                
                  href={`#${item.id}`}
                  onClick={() => setActiveSection(item.id)}
                  className={`
                    text-sm font-medium transition-colors
                    ${activeSection === item.id 
                      ? 'text-primary-500' 
                      : 'text-text-secondary hover:text-white'
                    }
                  `}
                >
                  {item.label}
                  {activeSection === item.id && (
                    <motion.div
                      layoutId="activeIndicator"
                      className="h-0.5 bg-primary-500 mt-1"
                    />
                  )}
                </a>
              </li>
            ))}
          </ul>
          
          {/* GitHub Link */}
          
            href="https://github.com/yourusername/dissentgate"
            target="_blank"
            className="btn-md bg-white/10 hover:bg-white/20 border border-white/20"
          >
            View on GitHub
          </a>
        </div>
      </div>
    </nav>
  );
}
```

### 7.3.3 Hero Section

**File**: `components/HeroSection.tsx`

```tsx
'use client';

import { motion } from 'framer-motion';
import { ArrowRight, Shield, Brain, Network } from 'lucide-react';

export default function HeroSection() {
  return (
    <section className="relative min-h-screen flex items-center justify-center overflow-hidden">
      {/* Animated background grid */}
      <div className="absolute inset-0 bg-[linear-gradient(to_right,#1e293b_1px,transparent_1px),linear-gradient(to_bottom,#1e293b_1px,transparent_1px)] bg-[size:4rem_4rem] [mask-image:radial-gradient(ellipse_60%_50%_at_50%_0%,#000_70%,transparent_110%)]" />
      
      <div className="relative z-10 max-w-6xl mx-auto px-6 text-center">
        {/* Badge */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="inline-flex items-center space-x-2 bg-primary-500/10 border border-primary-500/20 rounded-full px-4 py-2 mb-8"
        >
          <Shield className="w-4 h-4 text-primary-500" />
          <span className="text-sm text-primary-400">Multi-Agent AI Consensus</span>
        </motion.div>
        
        {/* Title */}
        <motion.h1
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 }}
          className="text-6xl md:text-7xl font-bold mb-6"
        >
          From Stochastic AI to{' '}
          <span className="bg-gradient-to-r from-primary-500 to-secondary-500 bg-clip-text text-transparent">
            Deterministic Consensus
          </span>
        </motion.h1>
        
        {/* Subtitle */}
        <motion.p
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.2 }}
          className="text-xl text-text-secondary mb-12 max-w-3xl mx-auto"
        >
          DissentGate achieves <span className="text-success-500 font-semibold">92-97% accuracy</span> through 
          reputation-weighted multi-agent deliberation, reducing AI hallucinations by over 80%.
        </motion.p>
        
        {/* Stats Grid */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.3 }}
          className="grid grid-cols-3 gap-8 mb-12 max-w-4xl mx-auto"
        >
          <StatCard
            icon={<Brain className="w-6 h-6" />}
            value="4"
            label="Diverse Models"
          />
          <StatCard
            icon={<Network className="w-6 h-6" />}
            value="95%"
            label="Consensus Accuracy"
          />
          <StatCard
            icon={<Shield className="w-6 h-6" />}
            value="80%"
            label="Error Reduction"
          />
        </motion.div>
        
        {/* CTA Buttons */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.4 }}
          className="flex items-center justify-center space-x-4"
        >
          
            href="#demo"
            className="btn-lg bg-gradient-to-r from-primary-500 to-secondary-500 hover:shadow-[0_0_20px_var(--glow-blue)] transition-shadow"
          >
            Try Live Demo
            <ArrowRight className="w-5 h-5 ml-2" />
          </a>
          
            href="#docs"
            className="btn-lg bg-white/10 hover:bg-white/20 border border-white/20"
          >
            Read Documentation
          </a>
        </motion.div>
      </div>
    </section>
  );
}

function StatCard({ icon, value, label }: { icon: React.ReactNode; value: string; label: string }) {
  return (
    <div className="card-md bg-bg-secondary border border-white/10 hover:border-primary-500/50 transition-colors">
      <div className="text-primary-500 mb-3">{icon}</div>
      <div className="text-4xl font-bold mb-2">{value}</div>
      <div className="text-sm text-text-secondary">{label}</div>
    </div>
  );
}
```

### 7.3.4 Live Predictor Component

**File**: `components/LivePredictor.tsx`

```tsx
'use client';

import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Send, Loader2 } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';

export default function LivePredictor() {
  const [message, setMessage] = useState('');
  
  const prediction = useMutation({
    mutationFn: async (text: string) => {
      const res = await fetch('/api/v1/predict', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, include_reasoning: true })
      });
      return res.json();
    }
  });
  
  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (message.trim()) {
      prediction.mutate(message);
    }
  };
  
  return (
    <div className="max-w-5xl mx-auto px-6 py-20">
      <h2 className="text-4xl font-bold mb-4 text-center">
        Test the Consensus Engine
      </h2>
      <p className="text-text-secondary text-center mb-12 max-w-2xl mx-auto">
        Enter any message below and watch 4 AI agents deliberate in real-time to classify it as spam or legitimate.
      </p>
      
      {/* Input Form */}
      <form onSubmit={handleSubmit} className="mb-12">
        <div className="flex space-x-4">
          <input
            type="text"
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Enter a message to classify..."
            className="flex-1 input-md bg-bg-secondary border border-white/10 focus:border-primary-500 outline-none transition-colors"
          />
          <button
            type="submit"
            disabled={prediction.isPending || !message.trim()}
            className="btn-md bg-primary-500 hover:bg-primary-600 disabled:opacity-50 disabled:cursor-not-allowed flex items-center space-x-2"
          >
            {prediction.isPending ? (
              <>
                <Loader2 className="w-5 h-5 animate-spin" />
                <span>Analyzing...</span>
              </>
            ) : (
              <>
                <Send className="w-5 h-5" />
                <span>Analyze</span>
              </>
            )}
          </button>
        </div>
      </form>
      
      {/* Results */}
      <AnimatePresence>
        {prediction.data && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -20 }}
            className="space-y-6"
          >
            {/* Consensus Result */}
            <ConsensusCard result={prediction.data} />
            
            {/* Individual Votes */}
            <VotesGrid votes={prediction.data.votes} />
            
            {/* Agent Weights */}
            <WeightsChart weights={prediction.data.agent_weights} />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function ConsensusCard({ result }: { result: any }) {
  const isSpam = result.consensus_decision === 'spam';
  
  return (
    <div className={`
      card-lg border-2 
      ${isSpam 
        ? 'bg-danger-500/10 border-danger-500' 
        : 'bg-success-500/10 border-success-500'
      }
    `}>
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-2xl font-bold">Consensus Result</h3>
        <span className="text-sm text-text-secondary">
          {result.processing_time_ms.toFixed(2)}ms
        </span>
      </div>
      
      <div className="grid grid-cols-2 gap-6">
        <div>
          <div className="text-sm text-text-secondary mb-2">Classification</div>
          <div className={`
            text-4xl font-bold
            ${isSpam ? 'text-danger-500' : 'text-success-500'}
          `}>
            {result.consensus_decision.toUpperCase()}
          </div>
        </div>
        
        <div>
          <div className="text-sm text-text-secondary mb-2">Confidence</div>
          <div className="text-4xl font-bold">
            {(result.consensus_confidence * 100).toFixed(1)}%
          </div>
        </div>
      </div>
      
      {/* Confidence Bar */}
      <div className="mt-6">
        <div className="h-3 bg-bg-tertiary rounded-full overflow-hidden">
          <motion.div
            initial={{ width: 0 }}
            animate={{ width: `${result.consensus_confidence * 100}%` }}
            className={`
              h-full rounded-full
              ${isSpam ? 'bg-danger-500' : 'bg-success-500'}
            `}
          />
        </div>
      </div>
    </div>
  );
}

function VotesGrid({ votes }: { votes: any[] }) {
  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
      {votes.map((vote, idx) => (
        <motion.div
          key={vote.agent_id}
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay: idx * 0.1 }}
          className="card-md bg-bg-secondary border border-white/10 hover:border-primary-500/50 transition-colors"
        >
          {/* Agent Name */}
          <div className="text-xs text-text-muted mb-2 uppercase tracking-wide">
            {vote.agent_id.replace('agent_', '')}
          </div>
          
          {/* Vote */}
          <div className={`
            text-2xl font-bold mb-2
            ${vote.prediction === 'spam' ? 'text-danger-500' : 'text-success-500'}
          `}>
            {vote.prediction}
          </div>
          
          {/* Confidence */}
          <div className="text-sm text-text-secondary mb-3">
            {(vote.confidence * 100).toFixed(1)}% confident
          </div>
          
          {/* Weight Badge */}
          <div className="inline-flex items-center space-x-1 bg-primary-500/10 border border-primary-500/20 rounded px-2 py-1">
            <span className="text-xs text-primary-400">Weight:</span>
            <span className="text-xs font-mono text-white">{vote.weight?.toFixed(2) || '1.00'}</span>
          </div>
        </motion.div>
      ))}
    </div>
  );
}
```

### 7.3.5 Metrics Dashboard

**File**: `components/MetricsDashboard.tsx`

```tsx
'use client';

import { useQuery } from '@tanstack/react-query';
import { LineChart, Line, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts';
import { TrendingUp, Target, Activity, Zap } from 'lucide-react';

export default function MetricsDashboard() {
  const { data: metrics } = useQuery({
    queryKey: ['metrics'],
    queryFn: async () => {
      const res = await fetch('/api/v1/metrics/summary');
      return res.json();
    },
    refetchInterval: 5000 // Refresh every 5s
  });
  
  if (!metrics) return <LoadingState />;
  
  return (
    <div className="max-w-7xl mx-auto px-6 py-20">
      <h2 className="text-4xl font-bold mb-12 text-center">
        Performance Metrics
      </h2>
      
      {/* Key Metrics Grid */}
      <div className="grid grid-cols-4 gap-6 mb-12">
        <MetricCard
          icon={<TrendingUp className="w-6 h-6" />}
          label="Total Predictions"
          value={metrics.total_predictions.toLocaleString()}
          trend="+12% this week"
        />
        <MetricCard
          icon={<Target className="w-6 h-6" />}
          label="Consensus Accuracy"
          value={`${(metrics.consensus_accuracy * 100).toFixed(2)}%`}
          trend="Above baseline"
          trendPositive
        />
        <MetricCard
          icon={<Activity className="w-6 h-6" />}
          label="Avg Confidence"
          value={`${(metrics.average_confidence * 100).toFixed(1)}%`}
        />
        <MetricCard
          icon={<Zap className="w-6 h-6" />}
          label="Avg Response Time"
          value="47ms"
        />
      </div>
      
      {/* Charts Grid */}
      <div className="grid grid-cols-2 gap-8">
        {/* Accuracy Over Time */}
        <div className="card-lg bg-bg-secondary border border-white/10">
          <h3 className="text-xl font-semibold mb-6">Accuracy Over Time</h3>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={metrics.accuracy_history}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis 
                dataKey="round" 
                stroke="#64748b"
                fontSize={12}
              />
              <YAxis 
                stroke="#64748b"
                fontSize={12}
                domain={[0, 1]}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#131829',
                  border: '1px solid #1e293b',
                  borderRadius: '8px'
                }}
              />
              <Legend />
              <Line
                type="monotone"
                dataKey="consensus"
                stroke="#0ea5e9"
                strokeWidth={2}
                name="Consensus"
              />
              <Line
                type="monotone"
                dataKey="individual_avg"
                stroke="#a855f7"
                strokeWidth={2}
                name="Individual Avg"
                strokeDasharray="5 5"
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
        
        {/* Agent Performance Comparison */}
        <div className="card-lg bg-bg-secondary border border-white/10">
          <h3 className="text-xl font-semibold mb-6">Agent Performance</h3>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={metrics.agent_performance}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis 
                dataKey="agent_id" 
                stroke="#64748b"
                fontSize={12}
              />
              <YAxis 
                stroke="#64748b"
                fontSize={12}
                domain={[0, 1]}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#131829',
                  border: '1px solid #1e293b',
                  borderRadius: '8px'
                }}
              />
              <Bar 
                dataKey="accuracy" 
                fill="#0ea5e9"
                radius={[8, 8, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
        
        {/* Weight Evolution */}
        <div className="card-lg bg-bg-secondary border border-white/10 col-span-2">
          <h3 className="text-xl font-semibold mb-6">Agent Weight Evolution</h3>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={metrics.weight_history}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis 
                dataKey="round" 
                stroke="#64748b"
                fontSize={12}
              />
              <YAxis 
                stroke="#64748b"
                fontSize={12}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#131829',
                  border: '1px solid #1e293b',
                  borderRadius: '8px'
                }}
              />
              <Legend />
              <Line type="monotone" dataKey="naive_bayes" stroke="#22c55e" strokeWidth={2} />
              <Line type="monotone" dataKey="svm" stroke="#ef4444" strokeWidth={2} />
              <Line type="monotone" dataKey="random_forest" stroke="#a855f7" strokeWidth={2} />
              <Line type="monotone" dataKey="logistic_regression" stroke="#f59e0b" strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}

function MetricCard({ icon, label, value, trend, trendPositive }: any) {
  return (
    <div className="card-md bg-bg-secondary border border-white/10 hover:border-primary-500/30 transition-colors">
      <div className="flex items-center justify-between mb-4">
        <div className="text-primary-500">{icon}</div>
        {trend && (
          <span className={`
            text-xs
            ${trendPositive ? 'text-success-500' : 'text-text-muted'}
          `}>
            {trend}
          </span>
        )}
      </div>
      <div className="text-3xl font-bold mb-1">{value}</div>
      <div className="text-sm text-text-secondary">{label}</div>
    </div>
  );
}
```

---

# 8. Evaluation & Metrics

## 8.1 Evaluation Framework

### 8.1.1 Core Metrics

| Metric | Formula | Target | Purpose |
|--------|---------|--------|---------|
| **Consensus Accuracy** | `correct_consensus / total_problems` | >92% | Overall system performance |
| **Individual Accuracy** | `correct_individual / total_votes` | 75-85% | Baseline comparison |
| **Improvement Ratio** | `consensus_acc / avg_individual_acc` | >1.10 | Prove consensus adds value |
| **Confidence Calibration** | `|confidence - actual_accuracy|` | <0.05 | Measure overconfidence |
| **Weight Convergence** | `std_dev(weights) after N rounds` | Decreasing | System is learning |

### 8.1.2 Experiment Suite

**File**: `experiments/run_experiments.py`

```python
class ExperimentRunner:
    def __init__(self, data, consensus_engine):
        self.data = data
        self.engine = consensus_engine
        self.results = []
    
    def run_full_suite(self):
        """Run all experiments and save results"""
        
        print("="*70)
        print("DISSENTGATE EVALUATION SUITE")
        print("="*70)
        
        # Experiment 1: Baseline Comparison
        exp1 = self.experiment_baseline_comparison()
        
        # Experiment 2: Weight Evolution
        exp2 = self.experiment_weight_evolution()
        
        # Experiment 3: Byzantine Resistance
        exp3 = self.experiment_byzantine_resistance()
        
        # Experiment 4: Confidence Calibration
        exp4 = self.experiment_confidence_calibration()
        
        # Experiment 5: Convergence Analysis
        exp5 = self.experiment_convergence_analysis()
        
        # Generate report
        self.generate_report([exp1, exp2, exp3, exp4, exp5])
    
    def experiment_baseline_comparison(self):
        """Compare consensus vs individual models"""
        print("\n[Experiment 1] Baseline Comparison")
        print("-"*70)
        
        X_test, y_test = self.data['X_test'], self.data['y_test']
        
        # Individual accuracies
        individual_results = {}
        for agent_id, agent in self.engine.agents.items():
            preds = [agent.predict(X_test[i].reshape(1, -1), False) 
                    for i in range(len(X_test))]
            acc = accuracy_score(y_test, preds)
            individual_results[agent_id] = acc
            print(f"  {agent_id:20s}: {acc*100:.2f}%")
        
        # Consensus accuracy
        consensus_preds = []
        for i in range(len(X_test)):
            result = self.engine.reach_consensus(
                X_test[i], 
                f"test_{i}", 
                y_test[i]
            )
            consensus_preds.append(result.decision)
        
        consensus_acc = accuracy_score(y_test, consensus_preds)
        print(f"\n  Consensus Accuracy:  {consensus_acc*100:.2f}%")
        
        improvement = consensus_acc / np.mean(list(individual_results.values()))
        print(f"  Improvement Ratio:   {improvement:.2f}x")
        
        return {
            'name': 'baseline_comparison',
            'individual_accuracies': individual_results,
            'consensus_accuracy': consensus_acc,
            'improvement_ratio': improvement
        }
    
    def experiment_weight_evolution(self):
        """Track how weights change over time"""
        print("\n[Experiment 2] Weight Evolution")
        print("-"*70)
        
        # Reset weights
        for agent in self.engine.agents.values():
            agent.weight = 1.0
        
        X_test, y_test = self.data['X_test'], self.data['y_test']
        
        weight_history = {agent_id: [] for agent_id in self.engine.agents.keys()}
        
        # Run 500 rounds
        for i in range(min(500, len(X_test))):
            # Consensus
            self.engine.reach_consensus(X_test[i], f"evo_{i}", y_test[i])
            
            # Record weights every 10 rounds
            if i % 10 == 0:
                for agent_id, agent in self.engine.agents.items():
                    weight_history[agent_id].append(agent.weight)
        
        # Plot evolution
        plt.figure(figsize=(12, 6))
        for agent_id, weights in weight_history.items():
            plt.plot(weights, label=agent_id, linewidth=2)
        
        plt.xlabel('Round (x10)')
        plt.ylabel('Weight')
        plt.title('Agent Weight Evolution Over Time')
        plt.legend()
        plt.grid(alpha=0.3)
        plt.savefig('outputs/weight_evolution.png', dpi=300, bbox_inches='tight')
        
        print(f"  Final weights:")
        for agent_id, agent in self.engine.agents.items():
            print(f"    {agent_id:20s}: {agent.weight:.3f}")
        
        return {
            'name': 'weight_evolution',
            'weight_history': weight_history,
            'final_weights': {aid: agent.weight for aid, agent in self.engine.agents.items()}
        }
    
    def experiment_byzantine_resistance(self):
        """Test with one intentionally wrong agent"""
        print("\n[Experiment 3] Byzantine Resistance")
        print("-"*70)
        
        # Create malicious agent that always predicts opposite
        class MaliciousAgent:
            def __init__(self):
                self.agent_id = "malicious"
                self.weight = 1.0
            
            def predict(self, X, return_confidence=True):
                # Always wrong on purpose
                wrong_answer = 1  # Always spam
                return {
                    'agent_id': self.agent_id,
                    'prediction': wrong_answer,
                    'confidence': 0.99,  # High confidence!
                    'reasoning': "I am malicious"
                }
        
        # Add to pool
        self.engine.agents['malicious'] = MaliciousAgent()
        
        X_test, y_test = self.data['X_test'][:100], self.data['y_test'][:100]
        
        consensus_correct = 0
        malicious_weight_history = []
        
        for i in range(len(X_test)):
            result = self.engine.reach_consensus(X_test[i], f"byz_{i}", y_test[i])
            if result.decision == y_test[i]:
                consensus_correct += 1
            malicious_weight_history.append(self.engine.agents['malicious'].weight)
        
        accuracy_with_byzantine = consensus_correct / len(X_test)
        
        print(f"  Accuracy with Byzantine agent: {accuracy_with_byzantine*100:.2f}%")
        print(f"  Malicious weight: {self.engine.agents['malicious'].weight:.3f}")
        print(f"  System {'RESISTED' if accuracy_with_byzantine > 0.90 else 'FAILED'}")
        
        # Remove malicious agent
        del self.engine.agents['malicious']
        
        return {
            'name': 'byzantine_resistance',
            'accuracy': accuracy_with_byzantine,
            'malicious_final_weight': malicious_weight_history[-1],
            'resisted': accuracy_with_byzantine > 0.90
        }
    
    def generate_report(self, experiments):
        """Generate comprehensive HTML report"""
        
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>DissentGate Evaluation Report</title>
            <style>
                body {{ font-family: 'Inter', sans-serif; background: #0A0E27; color: #F8FAFC; padding: 40px; }}
                h1 {{ color: #0EA5E9; }}
                table {{ border-collapse: collapse; width: 100%; margin: 20px 0; }}
                th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #1e293b; }}
                th {{ background: #131829; }}
            </style>
        </head>
        <body>
            <h1>DissentGate Evaluation Report</h1>
            <p>Generated: {datetime.now().isoformat()}</p>
            
            <h2>Summary</h2>
            <table>
                <tr><th>Metric</th><th>Value</th></tr>
                <tr><td>Consensus Accuracy</td><td>{experiments[0]['consensus_accuracy']*100:.2f}%</td></tr>
                <tr><td>Improvement Ratio</td><td>{experiments[0]['improvement_ratio']:.2f}x</td></tr>
                <tr><td>Byzantine Resistance</td><td>{'PASS' if experiments[2]['resisted'] else 'FAIL'}</td></tr>
            </table>
            
            <!-- Add more sections -->
        </body>
        </html>
        """
        
        with open('outputs/evaluation_report.html', 'w') as f:
            f.write(html)
        
        print("\n" + "="*70)
        print("Report saved to outputs/evaluation_report.html")
        print("="*70)
```

---

# 9. Deployment & Infrastructure

## 9.1 Development Environment

```bash
# Project structure
dissentgate/
├── backend/
│   ├── api/
│   │   ├── main.py
│   │   └── routes/
│   ├── models/
│   │   ├── naive_bayes.py
│   │   ├── svm.py
│   │   ├── random_forest.py
│   │   └── logistic_regression.py
│   ├── consensus_protocol.py
│   ├── data_preprocessing.py
│   └── requirements.txt
├── frontend/
│   ├── app/
│   │   ├── page.tsx
│   │   └── layout.tsx
│   ├── components/
│   ├── public/
│   └── package.json
├── experiments/
│   ├── run_experiments.py
│   └── notebooks/
├── data/
│   └── spam.csv
├── outputs/
│   ├── models/
│   ├── logs/
│   └── reports/
└── README.md
```

## 9.2 Deployment Stack

```yaml
Backend Hosting: Railway.app (free tier)
Frontend Hosting: Vercel (free tier)
Database: Supabase PostgreSQL (free tier)
Monitoring: Better Stack (free tier)
CI/CD: GitHub Actions
```

## 9.3 Docker Configuration

**File**: `Dockerfile`

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy code
COPY backend/ .

# Expose port
EXPOSE 8000

# Run
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

# 10. Implementation Timeline

## Week 1-2: Foundation
- [ ] Setup project structure
- [ ] Implement data preprocessing
- [ ] Train 4 baseline models
- [ ] Test individual accuracies

## Week 3-4: Consensus Engine
- [ ] Build RWPV protocol
- [ ] Implement weight updates
- [ ] Run 500-round simulation
- [ ] Validate consensus > individual

## Week 5-6: Backend API
- [ ] FastAPI endpoints
- [ ] PostgreSQL integration
- [ ] Logging system
- [ ] API documentation

## Week 7-8: Frontend
- [ ] Next.js setup
- [ ] Design system implementation
- [ ] Live predictor component
- [ ] Metrics dashboard

## Week 9-10: Experiments & Evaluation
- [ ] Run full experiment suite
- [ ] Generate visualizations
- [ ] Write analysis report
- [ ] Performance optimization

## Week 11-12: Deployment & Documentation
- [ ] Deploy to production
- [ ] Write comprehensive docs
- [ ] Create demo video
- [ ] Prepare for interviews

---

# 📌 **Success Criteria**

✅ Consensus accuracy > 92%  
✅ Improvement ratio > 1.10x  
✅ Byzantine resistance test passed  
✅ Full deliberation logs available  
✅ Professional website deployed  
✅ Sub-100ms inference time  
✅ Complete documentation  

---

**This specification document provides everything needed to build DissentGate from scratch. A junior developer or AI coding agent can follow this step-by-step to create a production-grade multi-agent consensus system.**