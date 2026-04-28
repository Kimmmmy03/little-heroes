from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Literal
from anthropic import Anthropic
from openai import OpenAI
from langchain_community.document_loaders import DirectoryLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
import asyncio
import base64
import os
import re
from dotenv import load_dotenv
import requests
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.colors import HexColor
from io import BytesIO

load_dotenv()
app = FastAPI()

ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:8501,http://127.0.0.1:8501",
    ).split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Initialize clients
anthropic_client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

FAISS_INDEX_DIR = os.path.join(os.path.dirname(__file__), '..', '.faiss_index')
HF_CACHE_DIR = os.path.join(os.path.dirname(__file__), '..', '.hf_cache')


def _build_embeddings():
    return HuggingFaceEmbeddings(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        cache_folder=HF_CACHE_DIR,
        encode_kwargs={'normalize_embeddings': False},
    )


def load_knowledge_base():
    embeddings = _build_embeddings()

    # Try to load a persisted index first
    if os.path.isdir(FAISS_INDEX_DIR):
        try:
            print(f"📦 Loading FAISS index from {FAISS_INDEX_DIR}")
            return FAISS.load_local(
                FAISS_INDEX_DIR,
                embeddings,
                allow_dangerous_deserialization=True,  # we wrote this file ourselves
            )
        except Exception as e:
            print(f"⚠️ Could not load persisted index ({e}); rebuilding")

    # Fall through: build from markdown
    possible_paths = [
        './knowledge_base',
        '../knowledge_base',
        'knowledge_base',
        os.path.join(os.path.dirname(__file__), 'knowledge_base'),
        os.path.join(os.path.dirname(__file__), '..', 'knowledge_base')
    ]

    for kb_path in possible_paths:
        if not os.path.exists(kb_path):
            continue
        print(f"📁 Found knowledge base at: {kb_path}")
        try:
            loader = DirectoryLoader(
                kb_path,
                glob="**/*.md",
                loader_cls=TextLoader,
                loader_kwargs={'encoding': 'utf-8'}
            )
            documents = loader.load()

            if not documents:
                print(f"⚠️ No markdown files found in {kb_path}")
                continue

            text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=1000,
                chunk_overlap=200
            )
            texts = text_splitter.split_documents(documents)

            vectorstore = FAISS.from_documents(texts, embeddings)
            print(f"✅ Loaded {len(documents)} documents from knowledge base!")
            try:
                vectorstore.save_local(FAISS_INDEX_DIR)
                print(f"💾 Persisted FAISS index to {FAISS_INDEX_DIR}")
            except Exception as e:
                print(f"⚠️ Could not persist index: {e}")
            return vectorstore
        except Exception as e:
            print(f"⚠️ Error loading from {kb_path}: {e}")
            continue

    print("⚠️ Could not find knowledge base in any expected location")
    return None


vectorstore = load_knowledge_base()

ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")
OPENAI_AVAILABLE = bool(os.getenv("OPENAI_API_KEY"))


class StoryRequest(BaseModel):
    child_name: str
    age: int
    condition: str
    interests: str
    output_type: Literal["text", "storybook"] = "text"

    model_config = {"extra": "ignore"}  # tolerate stale "treatment" field from old clients


def retrieve_medical_context(condition: str, age: int):
    if not vectorstore:
        return "Medical context unavailable."

    query = f"{condition} for {age} year old child"
    docs = vectorstore.similarity_search(query, k=3)
    context = "\n\n".join([doc.page_content for doc in docs])
    return context

UNSAFE_TERMS = (
    "scary", "scared", "frightening", "terrifying",
    "painful", "agony", "agonizing",
    "dangerous", "deadly", "lethal",
    "death", "die", "dies", "dying", "dead", "kill", "killed",
    "blood", "bleeding",
)
_UNSAFE_RE = re.compile(r"\b(" + "|".join(UNSAFE_TERMS) + r")\b", re.IGNORECASE)


def safety_check(*texts: str) -> bool:
    """Return False if any provided text contains an unsafe whole-word match."""
    return not any(_UNSAFE_RE.search(t) for t in texts if t)

def generate_storybook_content(story: str, child_name: str, interests: str, age: int):
    """Break story into pages with illustration prompts"""
    prompt = f"""Break this story into exactly 4 storybook pages. For each page:
- Provide the text (2-3 sentences max per page)
- Create a detailed illustration prompt for a 2D flat-style children's book image

Story: {story}

Format each page as:
PAGE X:
TEXT: [page text]
ILLUSTRATION: [detailed prompt for 2D flat illustration featuring {child_name}, age {age}, in a simple, colorful, flat cartoon style with minimal shadows and clean shapes]

Create exactly 4 pages now:"""

    message = anthropic_client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}]
    )
    
    content = message.content[0].text
    
    # Parse pages
    pages = []
    current_page = {}
    
    for line in content.split('\n'):
        line = line.strip()
        if line.startswith('PAGE'):
            if current_page:
                pages.append(current_page)
            current_page = {'page_num': line}
        elif line.startswith('TEXT:'):
            current_page['text'] = line.replace('TEXT:', '').strip()
        elif line.startswith('ILLUSTRATION:'):
            current_page['illustration_prompt'] = line.replace('ILLUSTRATION:', '').strip()
    
    if current_page:
        pages.append(current_page)
    
    # Limit to 4 pages max
    return pages[:4]

def generate_illustration_dalle(prompt: str, page_num: int):
    """Generate illustration using DALL-E 3"""
    if not OPENAI_AVAILABLE:
        print(f"⚠️ No OpenAI API key, using placeholder for page {page_num}")
        return None
    
    print(f"🎨 Generating illustration {page_num} with DALL-E 3...")
    
    # Enhanced prompt for 2D flat illustration style
    full_prompt = f"{prompt}, 2D flat illustration, simple flat design, children's book art, colorful and friendly cartoon style, flat vector art, minimal shadows, bright colors, clean shapes, 2D design, flat style storybook illustration, whimsical 2D art, appropriate for children"
    
    try:
        response = openai_client.images.generate(
            model="dall-e-3",
            prompt=full_prompt,
            size="1024x1024",  # DALL-E 3 sizes: 1024x1024, 1792x1024, 1024x1792
            quality="standard",  # "standard" or "hd"
            n=1,
        )
        
        image_url = response.data[0].url
        
        # Download image
        img_response = requests.get(image_url)
        
        if img_response.status_code == 200:
            print(f"✅ Illustration {page_num} generated")
            return BytesIO(img_response.content)
        else:
            print(f"❌ Failed to download illustration {page_num}")
            return None
            
    except Exception as e:
        print(f"❌ Error generating illustration {page_num}: {e}")
        return None

def create_pdf_storybook(pages, child_name: str, condition: str):
    """Create beautiful PDF storybook"""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.5*inch,
        leftMargin=0.5*inch,
        topMargin=0.75*inch,
        bottomMargin=0.75*inch
    )
    
    # Styles
    styles = getSampleStyleSheet()
    
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=28,
        textColor=HexColor('#4682b4'),
        spaceAfter=30,
        alignment=TA_CENTER,
        fontName='Helvetica-Bold'
    )
    
    text_style = ParagraphStyle(
        'StoryText',
        parent=styles['BodyText'],
        fontSize=14,
        leading=20,
        alignment=TA_JUSTIFY,
        spaceAfter=12,
        fontName='Helvetica'
    )
    
    story_elements = []
    
    # Cover page
    story_elements.append(Spacer(1, 1*inch))
    story_elements.append(Paragraph(f"{child_name}'s Special Story", title_style))
    story_elements.append(Spacer(1, 0.3*inch))
    story_elements.append(Paragraph(
        f"A brave journey through {condition}",
        ParagraphStyle('Subtitle', parent=styles['Normal'], fontSize=16, alignment=TA_CENTER, textColor=HexColor('#666666'))
    ))
    story_elements.append(PageBreak())
    
    # Story pages
    for i, page in enumerate(pages, 1):
        # Add illustration if available
        if page.get('image'):
            try:
                img = Image(page['image'], width=5*inch, height=5*inch)
                img.hAlign = 'CENTER'
                story_elements.append(Spacer(1, 0.5*inch))
                story_elements.append(img)
                story_elements.append(Spacer(1, 0.3*inch))
            except Exception as e:
                print(f"⚠️ Could not add image for page {i}: {e}")
        
        # Add text
        if page.get('text'):
            story_elements.append(Paragraph(page['text'], text_style))
        
        # Page break except for last page
        if i < len(pages):
            story_elements.append(PageBreak())
    
    # Build PDF
    doc.build(story_elements)
    buffer.seek(0)
    return buffer

@app.post("/generate-story")
async def generate_story(request: StoryRequest):
    try:
        print(f"\n{'='*50}")
        print(f"📝 Generating story for {request.child_name}")
        print(f"   Age: {request.age}, Condition: {request.condition}")
        print(f"   Output: {request.output_type}")
        print(f"{'='*50}\n")
        
        # 1. Retrieve medical context
        medical_context = retrieve_medical_context(
            request.condition,
            request.age
        )
        
        # 2. Generate story
        prompt = f"""Using this medical information:

{medical_context}

Create a comforting, age-appropriate story for a {request.age}-year-old child named {request.child_name} who is going through {request.condition}.

The child enjoys {request.interests}.

Story Requirements:
- Positive and empowering tone
- Scientifically accurate but simple explanations
- Feature {request.child_name} as the brave hero
- Include elements related to their interests: {request.interests}
- Explain the experience as a helpful journey
- Use age-appropriate language for a {request.age}-year-old
- 5-7 paragraphs for storybook format
- Avoid scary or painful descriptions

Story:"""

        message = anthropic_client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=1500,
            messages=[{"role": "user", "content": prompt}]
        )
        
        story = message.content[0].text
        print(f"✅ Story generated ({len(story)} characters)")
        
        # 3. Safety check
        if not safety_check(story):
            raise HTTPException(
                status_code=400,
                detail="Generated story failed safety checks"
            )
        
        # 4. Generate storybook if requested
        pdf_data = None
        if request.output_type == "storybook":
            try:
                print("📚 Creating storybook pages...")
                pages = generate_storybook_content(
                    story,
                    request.child_name,
                    request.interests,
                    request.age
                )
                
                print(f"✅ Created {len(pages)} pages")

                # Safety check page text + illustration prompts before spending on DALL-E
                page_texts = [p.get('text', '') for p in pages]
                page_prompts = [p.get('illustration_prompt', '') for p in pages]
                if not safety_check(*page_texts, *page_prompts):
                    raise HTTPException(
                        status_code=400,
                        detail="Storybook pages failed safety checks"
                    )

                # Generate illustrations for all pages in parallel
                illustrations_to_make = [
                    (i, page) for i, page in enumerate(pages, 1)
                    if page.get('illustration_prompt')
                ]
                print(f"🎨 Generating {len(illustrations_to_make)} illustrations in parallel...")

                illustration_results = await asyncio.gather(*[
                    asyncio.to_thread(
                        generate_illustration_dalle,
                        page['illustration_prompt'],
                        i,
                    )
                    for i, page in illustrations_to_make
                ])

                page_images = []  # Store base64 images for web display
                for (i, page), image_data in zip(illustrations_to_make, illustration_results):
                    page['image'] = image_data
                    if image_data:
                        image_data.seek(0)
                        img_base64 = base64.b64encode(image_data.read()).decode('utf-8')
                        page_images.append({
                            'page': i,
                            'text': page.get('text', ''),
                            'image': img_base64
                        })
                        image_data.seek(0)  # Reset for PDF creation
                
                # Create PDF
                print("📄 Building PDF storybook...")
                pdf_buffer = create_pdf_storybook(
                    pages,
                    request.child_name,
                    request.condition
                )
                
                # Convert to base64 for transmission
                pdf_data = base64.b64encode(pdf_buffer.read()).decode('utf-8')
                
                print("✅ Storybook created successfully!")
                
            except Exception as e:
                print(f"❌ Storybook generation failed: {e}")
                import traceback
                traceback.print_exc()
                return {
                    "story": story,
                    "success": True,
                    "condition": request.condition,
                    "pdf_data": None,
                    "message": f"Story generated successfully, but storybook creation failed: {str(e)}"
                }
        
        print(f"✅ Request completed successfully\n")
        
        return {
            "story": story,
            "success": True,
            "condition": request.condition,
            "pdf_data": pdf_data,
            "pages": page_images if request.output_type == "storybook" else None,
            "message": "Generated successfully!" if pdf_data else None
        }
    
    except Exception as e:
        print(f"❌ Error: {e}\n")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/")
async def root():
    return {
        "message": "Cartoon Care - Pediatric Story API with DALL-E 3 Storybook Generation",
        "version": "3.0",
        "dalle_enabled": OPENAI_AVAILABLE
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "knowledge_base_loaded": vectorstore is not None,
        "openai_configured": OPENAI_AVAILABLE
    }