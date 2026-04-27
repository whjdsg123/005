import re
import math
from collections import Counter
from difflib import SequenceMatcher

class PlagiarismChecker:
    STOP_WORDS = {
        '的', '了', '是', '在', '我', '有', '和', '就', '不', '人', '都', '一', '一个',
        '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好',
        '自己', '这', '那', '她', '他', '它', '们', '这个', '那个', '什么', '怎么', '为什么',
        'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
        'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could',
        'should', 'may', 'might', 'must', 'shall', 'can', 'need', 'dare',
        'and', 'or', 'but', 'if', 'because', 'as', 'until', 'while', 'of',
        'at', 'by', 'for', 'with', 'about', 'against', 'between', 'into',
        'through', 'during', 'before', 'after', 'above', 'below', 'to', 'from',
        'up', 'down', 'in', 'out', 'on', 'off', 'over', 'under', 'again',
        'further', 'then', 'once', 'here', 'there', 'when', 'where', 'why',
        'how', 'all', 'each', 'few', 'more', 'most', 'other', 'some', 'such',
        'no', 'nor', 'not', 'only', 'own', 'same', 'so', 'than', 'too', 'very',
        's', 't', 'just', 'don', 'now', 'i', 'me', 'my', 'myself', 'we', 'our',
        'ours', 'ourselves', 'you', 'your', 'yours', 'yourself', 'yourselves',
        'he', 'him', 'his', 'himself', 'she', 'her', 'hers', 'herself', 'it',
        'its', 'itself', 'they', 'them', 'their', 'theirs', 'themselves', 'what',
        'which', 'who', 'whom', 'this', 'that', 'these', 'those', 'am'
    }

    @staticmethod
    def tokenize(text):
        text = text.lower()
        text = re.sub(r'[^\w\s]', ' ', text)
        text = re.sub(r'\s+', ' ', text)
        words = text.strip().split()
        words = [w for w in words if w not in PlagiarismChecker.STOP_WORDS and len(w) > 1]
        return words

    @staticmethod
    def jaccard_similarity(words1, words2):
        set1 = set(words1)
        set2 = set(words2)
        if not set1 and not set2:
            return 0.0
        if not set1 or not set2:
            return 0.0
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        return intersection / union if union > 0 else 0.0

    @staticmethod
    def cosine_similarity(words1, words2):
        vec1 = Counter(words1)
        vec2 = Counter(words2)
        
        all_words = set(vec1.keys()) | set(vec2.keys())
        
        dot_product = sum(vec1.get(w, 0) * vec2.get(w, 0) for w in all_words)
        norm1 = math.sqrt(sum(v ** 2 for v in vec1.values()))
        norm2 = math.sqrt(sum(v ** 2 for v in vec2.values()))
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)

    @staticmethod
    def sequence_similarity(text1, text2):
        return SequenceMatcher(None, text1, text2).ratio()

    @staticmethod
    def ngram_similarity(words1, words2, n=3):
        def get_ngrams(words, n):
            ngrams = []
            for i in range(len(words) - n + 1):
                ngrams.append(tuple(words[i:i + n]))
            return ngrams
        
        ngrams1 = get_ngrams(words1, n)
        ngrams2 = get_ngrams(words2, n)
        
        if not ngrams1 and not ngrams2:
            return 0.0
        if not ngrams1 or not ngrams2:
            return 0.0
        
        set1 = set(ngrams1)
        set2 = set(ngrams2)
        
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        
        return intersection / union if union > 0 else 0.0

    @staticmethod
    def calculate_similarity(text1, text2):
        words1 = PlagiarismChecker.tokenize(text1)
        words2 = PlagiarismChecker.tokenize(text2)
        
        if not words1 or not words2:
            return 0.0
        
        jaccard = PlagiarismChecker.jaccard_similarity(words1, words2)
        cosine = PlagiarismChecker.cosine_similarity(words1, words2)
        ngram = PlagiarismChecker.ngram_similarity(words1, words2, n=2)
        sequence = PlagiarismChecker.sequence_similarity(text1.lower(), text2.lower())
        
        weights = {
            'jaccard': 0.25,
            'cosine': 0.30,
            'ngram': 0.25,
            'sequence': 0.20
        }
        
        total_similarity = (
            jaccard * weights['jaccard'] +
            cosine * weights['cosine'] +
            ngram * weights['ngram'] +
            sequence * weights['sequence']
        )
        
        return total_similarity

    @staticmethod
    def check_plagiarism(new_content, existing_works, threshold=0.3):
        results = []
        
        for work in existing_works:
            similarity = PlagiarismChecker.calculate_similarity(new_content, work.content)
            
            if similarity >= threshold:
                results.append({
                    'work': work,
                    'similarity': similarity,
                    'details': PlagiarismChecker.generate_report(new_content, work.content, similarity)
                })
        
        results.sort(key=lambda x: x['similarity'], reverse=True)
        
        return results

    @staticmethod
    def generate_report(text1, text2, similarity):
        words1 = PlagiarismChecker.tokenize(text1)
        words2 = PlagiarismChecker.tokenize(text2)
        
        set1 = set(words1)
        set2 = set(words2)
        
        common_words = list(set1 & set2)
        common_words.sort(key=lambda w: words1.count(w) + words2.count(w), reverse=True)
        
        report = {
            'similarity_score': round(similarity * 100, 2),
            'common_words_count': len(common_words),
            'common_words': common_words[:20],
            'word_count_new': len(words1),
            'word_count_existing': len(words2),
            'unique_words_new': len(set1 - set2),
            'unique_words_existing': len(set2 - set1)
        }
        
        return report


def check_plagiarism_enhanced(new_content, existing_works, threshold=0.25):
    checker = PlagiarismChecker()
    results = checker.check_plagiarism(new_content, existing_works, threshold)
    
    if results:
        max_similarity = results[0]['similarity']
        most_similar_work = results[0]['work']
        details = results[0]['details']
        
        details_str = (
            f"相似度: {details['similarity_score']}%\n"
            f"共同词汇数: {details['common_words_count']}\n"
            f"新作品词数: {details['word_count_new']}\n"
            f"相似作品词数: {details['word_count_existing']}\n"
            f"主要共同词汇: {', '.join(details['common_words'][:10])}"
        )
        
        return max_similarity, most_similar_work, details_str
    
    return 0.0, None, None
