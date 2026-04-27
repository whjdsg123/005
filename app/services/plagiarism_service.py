import jieba
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from difflib import SequenceMatcher
import re
from collections import Counter
from app.models import DigitalAchievement
from app import db

class PlagiarismService:
    def __init__(self):
        jieba.initialize()
        self.stop_words = self._load_stop_words()
    
    def _load_stop_words(self):
        return set([
            '的', '了', '是', '在', '我', '有', '和', '就', '不', '人', '都', '一', '一个',
            '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好',
            '自己', '这', '那', '他', '她', '它', '们', '这个', '那个', '什么', '怎么',
            '为什么', '哪', '谁', '几', '多少', '啊', '吧', '呢', '吗', '呀', '哦', '嗯',
            'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
            'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could',
            'should', 'may', 'might', 'must', 'shall', 'can', 'need', 'dare',
            'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'from', 'as',
            'into', 'through', 'during', 'before', 'after', 'above', 'below',
            'between', 'under', 'again', 'further', 'then', 'once', 'and', 'but',
            'or', 'nor', 'so', 'if', 'because', 'as', 'until', 'while', 'of',
            'about', 'against', 'between', 'into', 'through', 'during', 'before',
            'after', 'above', 'below', 'to', 'from', 'up', 'down', 'in', 'out',
            'on', 'off', 'over', 'under', 'again', 'further', 'then', 'once'
        ])
    
    def preprocess_text(self, text):
        if not text:
            return ''
        
        text = re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9\s]', ' ', text)
        text = re.sub(r'\s+', ' ', text).strip().lower()
        
        words = jieba.lcut(text)
        words = [w for w in words if w not in self.stop_words and len(w) > 1]
        
        return ' '.join(words)
    
    def get_word_frequency(self, text):
        words = jieba.lcut(text)
        words = [w for w in words if w not in self.stop_words and len(w) > 1]
        return Counter(words)
    
    def jaccard_similarity(self, text1, text2):
        words1 = set(jieba.lcut(text1))
        words2 = set(jieba.lcut(text2))
        
        if not words1 or not words2:
            return 0.0
        
        intersection = words1 & words2
        union = words1 | words2
        
        return len(intersection) / len(union) if union else 0.0
    
    def cosine_similarity_score(self, text1, text2):
        processed1 = self.preprocess_text(text1)
        processed2 = self.preprocess_text(text2)
        
        if not processed1 or not processed2:
            return 0.0
        
        vectorizer = TfidfVectorizer()
        
        try:
            tfidf_matrix = vectorizer.fit_transform([processed1, processed2])
            similarity = cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])[0][0]
            return float(similarity)
        except:
            return 0.0
    
    def sequence_similarity(self, text1, text2):
        return SequenceMatcher(None, text1, text2).ratio()
    
    def n_gram_similarity(self, text1, text2, n=3):
        def get_ngrams(text, n):
            text = re.sub(r'\s+', '', text)
            if len(text) < n:
                return set()
            return set(text[i:i+n] for i in range(len(text)-n+1))
        
        grams1 = get_ngrams(text1, n)
        grams2 = get_ngrams(text2, n)
        
        if not grams1 or not grams2:
            return 0.0
        
        intersection = grams1 & grams2
        union = grams1 | grams2
        
        return len(intersection) / len(union) if union else 0.0
    
    def combined_similarity(self, text1, text2, weights=None):
        if weights is None:
            weights = {
                'cosine': 0.35,
                'jaccard': 0.25,
                'sequence': 0.2,
                'ngram': 0.2
            }
        
        cosine_score = self.cosine_similarity_score(text1, text2)
        jaccard_score = self.jaccard_similarity(text1, text2)
        sequence_score = self.sequence_similarity(text1, text2)
        ngram_score = self.n_gram_similarity(text1, text2)
        
        total_score = (
            cosine_score * weights['cosine'] +
            jaccard_score * weights['jaccard'] +
            sequence_score * weights['sequence'] +
            ngram_score * weights['ngram']
        )
        
        return {
            'total_score': round(total_score, 4),
            'cosine': round(cosine_score, 4),
            'jaccard': round(jaccard_score, 4),
            'sequence': round(sequence_score, 4),
            'ngram': round(ngram_score, 4)
        }
    
    def check_against_database(self, new_content, achievement_type=None, exclude_id=None):
        from app.models import DigitalAchievement
        
        query = DigitalAchievement.query.filter(
            DigitalAchievement.status != 'rejected'
        )
        
        if achievement_type:
            query = query.filter_by(achievement_type=achievement_type)
        
        if exclude_id:
            query = query.filter(DigitalAchievement.id != exclude_id)
        
        existing_achievements = query.all()
        
        if not existing_achievements:
            return {
                'max_similarity': 0.0,
                'similar_achievements': [],
                'is_high_risk': False
            }
        
        results = []
        for achievement in existing_achievements:
            if not achievement.content:
                continue
            
            similarity = self.combined_similarity(new_content, achievement.content)
            
            if similarity['total_score'] > 0.1:
                results.append({
                    'id': achievement.id,
                    'title': achievement.title,
                    'user_id': achievement.user_id,
                    'user_name': achievement.user.real_name if achievement.user else None,
                    'similarity': similarity['total_score'],
                    'similarity_details': similarity
                })
        
        results.sort(key=lambda x: x['similarity'], reverse=True)
        
        max_score = results[0]['similarity'] if results else 0.0
        
        return {
            'max_similarity': max_score,
            'similar_achievements': results[:10],
            'is_high_risk': max_score >= 0.75
        }
    
    def highlight_similar_segments(self, text1, text2, threshold=0.7):
        sentences1 = re.split(r'[。！？.!?]', text1)
        sentences2 = re.split(r'[。！？.!?]', text2)
        
        similar_segments = []
        
        for i, s1 in enumerate(sentences1):
            s1 = s1.strip()
            if not s1 or len(s1) < 10:
                continue
            
            for j, s2 in enumerate(sentences2):
                s2 = s2.strip()
                if not s2 or len(s2) < 10:
                    continue
                
                similarity = self.combined_similarity(s1, s2)
                if similarity['total_score'] >= threshold:
                    similar_segments.append({
                        'original_index': i,
                        'original_text': s1,
                        'matched_index': j,
                        'matched_text': s2,
                        'similarity': similarity['total_score']
                    })
        
        return similar_segments


plagiarism_service = PlagiarismService()
