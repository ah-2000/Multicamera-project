"""
Face Embedding Analysis Tool
Analyzes the quality of stored face embeddings and checks for potential confusion between persons.
"""

import pickle
import numpy as np
from pathlib import Path
from itertools import combinations

# Path to face database
FACE_DB_PATH = Path("data/database/face_database.pkl")

def load_face_database():
    """Load the face database pickle file"""
    if not FACE_DB_PATH.exists():
        print(f"Error: Face database not found at {FACE_DB_PATH}")
        return None

    with open(FACE_DB_PATH, 'rb') as f:
        return pickle.load(f)

def cosine_similarity(emb1, emb2):
    """Calculate cosine similarity between two embeddings"""
    return np.dot(emb1, emb2) / (np.linalg.norm(emb1) * np.linalg.norm(emb2))

def analyze_person_embeddings(person_id, embeddings):
    """Analyze embeddings for a single person"""
    if len(embeddings) < 2:
        return None

    # Filter out non-array embeddings
    valid_embeddings = []
    for emb in embeddings:
        if isinstance(emb, dict):
            continue
        if isinstance(emb, np.ndarray):
            valid_embeddings.append(emb)
        else:
            try:
                valid_embeddings.append(np.array(emb))
            except:
                continue

    if len(valid_embeddings) < 2:
        return None

    # Calculate internal consistency (similarity between same person's embeddings)
    similarities = []
    for emb1, emb2 in combinations(valid_embeddings, 2):
        sim = cosine_similarity(emb1, emb2)
        similarities.append(sim)

    return {
        'count': len(valid_embeddings),
        'min_similarity': min(similarities),
        'max_similarity': max(similarities),
        'avg_similarity': np.mean(similarities),
        'embeddings': valid_embeddings
    }

def analyze_cross_person_similarity(person_data):
    """Analyze similarity between different persons' embeddings"""
    results = []
    person_ids = list(person_data.keys())

    for id1, id2 in combinations(person_ids, 2):
        data1 = person_data[id1]
        data2 = person_data[id2]

        if data1 is None or data2 is None:
            continue

        # Compare all embeddings between two persons
        cross_similarities = []
        for emb1 in data1['embeddings']:
            for emb2 in data2['embeddings']:
                sim = cosine_similarity(emb1, emb2)
                cross_similarities.append(sim)

        if cross_similarities:
            results.append({
                'person1': id1,
                'person2': id2,
                'min_similarity': min(cross_similarities),
                'max_similarity': max(cross_similarities),
                'avg_similarity': np.mean(cross_similarities)
            })

    return results

def get_person_names():
    """Try to get person names from database"""
    try:
        import sqlite3
        db_path = Path("data/database/app.db")
        if not db_path.exists():
            return {}

        conn = sqlite3.connect(str(db_path))
        cursor = conn.cursor()
        cursor.execute("SELECT id, name FROM persons")
        names = {str(row[0]): row[1] for row in cursor.fetchall()}
        conn.close()
        return names
    except Exception as e:
        return {}

def main():
    print("=" * 60)
    print("FACE EMBEDDING ANALYSIS TOOL")
    print("=" * 60)

    # Load database
    face_db = load_face_database()
    if face_db is None:
        return

    # Get person names
    person_names = get_person_names()

    print(f"\nFound {len(face_db)} persons in database\n")

    # Analyze each person
    print("-" * 60)
    print("INDIVIDUAL PERSON ANALYSIS")
    print("-" * 60)

    person_data = {}
    for person_id, embeddings in face_db.items():
        name = person_names.get(str(person_id), f"Person {person_id}")
        analysis = analyze_person_embeddings(person_id, embeddings)
        person_data[person_id] = analysis

        if analysis:
            print(f"\n{name} (ID: {person_id}):")
            print(f"  Embeddings count: {analysis['count']}")
            print(f"  Internal consistency (same person similarity):")
            print(f"    Min: {analysis['min_similarity']:.4f}")
            print(f"    Max: {analysis['max_similarity']:.4f}")
            print(f"    Avg: {analysis['avg_similarity']:.4f}")

            if analysis['avg_similarity'] < 0.5:
                print(f"  WARNING: Low internal consistency! Photos may be too different.")
        else:
            emb_count = len([e for e in embeddings if not isinstance(e, dict)])
            print(f"\n{name} (ID: {person_id}):")
            print(f"  Embeddings count: {emb_count}")
            if emb_count < 2:
                print(f"  NOTE: Only 1 embedding - add more photos for better recognition")

    # Cross-person analysis
    print("\n" + "-" * 60)
    print("CROSS-PERSON SIMILARITY ANALYSIS")
    print("-" * 60)
    print("(Lower similarity = better distinction between persons)")
    print("(Similarity > 0.50 may cause confusion!)\n")

    cross_results = analyze_cross_person_similarity(person_data)

    # Sort by max similarity (most likely to be confused)
    cross_results.sort(key=lambda x: x['max_similarity'], reverse=True)

    problematic_pairs = []
    for result in cross_results:
        name1 = person_names.get(str(result['person1']), f"Person {result['person1']}")
        name2 = person_names.get(str(result['person2']), f"Person {result['person2']}")

        is_problematic = result['max_similarity'] >= 0.50

        if is_problematic:
            problematic_pairs.append((name1, name2, result['max_similarity']))
            marker = " *** LIKELY TO BE CONFUSED ***"
        elif result['max_similarity'] >= 0.40:
            marker = " (borderline)"
        else:
            marker = ""

        print(f"{name1} vs {name2}:")
        print(f"  Max similarity: {result['max_similarity']:.4f}{marker}")
        print(f"  Avg similarity: {result['avg_similarity']:.4f}")
        print()

    # Summary
    print("=" * 60)
    print("SUMMARY & RECOMMENDATIONS")
    print("=" * 60)

    if problematic_pairs:
        print(f"\nPROBLEM DETECTED: {len(problematic_pairs)} pair(s) may be confused!")
        print("\nProblematic pairs:")
        for name1, name2, sim in problematic_pairs:
            print(f"  - {name1} and {name2} (similarity: {sim:.4f})")

        print("\nRECOMMENDATIONS:")
        print("1. Delete and re-enroll these persons with better photos")
        print("2. Use photos with:")
        print("   - Better lighting")
        print("   - Different angles (front, slight left, slight right)")
        print("   - Same distance as camera view")
        print("   - Clear, unobstructed face")
        print("3. Ensure photos are of distinct, different individuals")
        print("4. Consider increasing recognition threshold (currently 0.50)")
    else:
        print("\nAll persons are well-distinguished!")
        print("No problematic similarity detected between enrolled persons.")

    print("\n" + "=" * 60)

if __name__ == "__main__":
    main()
