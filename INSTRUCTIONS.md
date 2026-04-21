## What we are going to build

A chatbot base on rag+llm calls system.

### Stacks
- llm api : ollama(gemma4 24B bf16)
- vector DB : milvusDB(check docker in '/home/ubuntu/llm_projects/ckd_ui')
- coding stack : python, typescript

### Features
- chatbot : send message, edit message.
- system : error handling(generation error etc..)

(1) Simple chatbot that can talk about uploaded,stored pdf data in milvus
(2) Chatbot view must have 2 tab, first is chatbot tab and the second is upload file tab which makes user to upload pdf to milvusDB

- MilvusDB must use :[
    - context base retrieval : when chunk made, add llm base <context> information. For example, '<context>(short structured informations about what is this chunk about)</context> + <chunk>(original chunk)</chunk>'
    - must take page number, file name
    - dense and sparse combined hybrid search. Use reranker(bge reranker) presented natively in MilvusDB
]

Ask more if you need clarificaiton.