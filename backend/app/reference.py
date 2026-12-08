"""Versioned, read-only source references and reversible setup suggestions."""
from pathlib import Path
from typing import Literal,Annotated
import hashlib,json,secrets
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from app.database import get_database_session
from app.models import ReferenceResourceModel,ReferenceCardModel

router=APIRouter(prefix="/api",tags=["Reference library"])
SEEDS=Path(__file__).resolve().parent/'seeds'


def seed_library(engine, directory=SEEDS):
    """New version IDs are required for source updates; never alter game tables."""
    with Session(engine) as session:
        for filename in sorted(directory.glob('*.json')):
            data=json.loads(filename.read_text(encoding='utf-8'))
            fingerprint=hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
            existing=session.get(ReferenceResourceModel,data['id'])
            if existing:
                if existing.source_hash!=fingerprint:raise ValueError(f'Reference source changed for {data["id"]}; use a new version ID instead of replacing the saved reference.')
                continue
            cards=data.get('cards',[])
            if not cards and (len(data.get('trends',[]))!=6 or len(data.get('impacts',[]))!=6
                or len(data.get('elements',[]))!=6 or any(len(row)!=8 for row in data.get('elements',[]))
                or len(data.get('paletteYes',[]))!=6 or len(data.get('paletteNo',[]))!=6):
                raise ValueError('Oracle must define six trends/impacts, a six-by-eight overlapping element grid, and six discussion examples per Palette column.')
            ids={card['id']:card for card in cards}
            if len(ids)!=len(cards):raise ValueError('Duplicate reference card IDs')
            for card in cards:
                parent=ids.get(card['parentId'])
                if card['kind']=='Period':
                    if parent is not None or card['parentId'] is not None:raise ValueError('Reference Period must be a root')
                elif parent is None or parent['kind'] != {'Event':'Period','Scene':'Event'}.get(card['kind']):raise ValueError('Invalid reference hierarchy')
            resource=ReferenceResourceModel(id=data['id'],kind='deck' if cards else 'oracle',title=data.get('title',data.get('name')),
                source_hash=fingerprint,data={key:value for key,value in data.items() if key!='cards'})
            session.add(resource);session.flush()
            for card in cards:
                session.add(ReferenceCardModel(id=card['id'],resource_id=resource.id,parent_id=card['parentId'],kind=card['kind'],title=card['title'],
                    body=card['body'],author=card['author'],ordinal=card['ordinal'],position=card['position'],
                    data={key:value for key,value in card.items() if key not in {'id','parentId','kind','title','body','author','ordinal','position'}}))
        session.commit()


def require_resource(id,kind,session):
    item=session.get(ReferenceResourceModel,id)
    if item is None or item.kind!=kind:raise HTTPException(404,'Reference resource not found')
    return item


@router.get('/setup/oracles')
def list_oracles(session: Session=Depends(get_database_session)):
    return [{'id':item.id,'name':item.title,'sourceTitle':item.data['sourceTitle'],'sourcePages':item.data['sourcePages'],'method':item.data['method']}
        for item in session.scalars(select(ReferenceResourceModel).where(ReferenceResourceModel.kind=='oracle').order_by(ReferenceResourceModel.id))]


@router.get('/setup/oracles/{oracle_id}')
def get_oracle(oracle_id:str,session: Session=Depends(get_database_session)):
    return require_resource(oracle_id,'oracle',session).data


class OracleRoll(BaseModel):
    dice: list[Annotated[int,Field(strict=True,ge=1,le=6)]] | None = Field(default=None,min_length=6,max_length=6)
    swap: bool=False
    model_config={'extra':'forbid'}


@router.post('/setup/oracles/{oracle_id}/roll')
def roll_oracle(oracle_id:str,command:OracleRoll,session: Session=Depends(get_database_session)):
    data=require_resource(oracle_id,'oracle',session).data
    dice=command.dice if command.dice is not None else [secrets.randbelow(6)+1 for _ in range(6)]
    if any(die<1 or die>6 for die in dice):raise HTTPException(422,'Use exactly six d6 values, each from 1 to 6.')
    a=data['elements'][dice[2]-1][dice[1]-1]
    b=data['elements'][dice[5]-1][dice[4]+1]
    if command.swap:a,b=b,a
    trend,impact=data['trends'][dice[0]-1],data['impacts'][dice[3]-1]
    return {'oracleId':oracle_id,'dice':dice,'swapped':command.swap,'trend':trend,'elementA':a,'impact':impact,'elementB':b,
        'bigPicture':f'{trend} {a} {impact} {b}.','alternative':f'{trend} {b} {impact} {a}.',
        'paletteYes':data['paletteYes'][dice[1]-1],'paletteNo':data['paletteNo'][dice[4]-1],
        'paletteProvenance':data['paletteProvenance'],'sourceTitle':data['sourceTitle'],'sourcePages':data['sourcePages'],
        'notice':'Suggestions only. Interpret the Big Picture together; submit any agreed Palette entry through the normal per-player pass. A Yes is permission, not an established fact.'}


@router.get('/reference/decks')
def list_decks(session:Session=Depends(get_database_session)):
    return [{'id':item.id,'title':item.title,'bigPicture':item.data['bigPicture'],'sourceUrl':item.data['sourceUrl'],
        'cardCount':session.scalar(select(func.count()).select_from(ReferenceCardModel).where(ReferenceCardModel.resource_id==item.id)),
        'issues':item.data['issues']} for item in session.scalars(select(ReferenceResourceModel).where(ReferenceResourceModel.kind=='deck').order_by(ReferenceResourceModel.id))]


@router.get('/reference/decks/{deck_id}')
def get_deck(deck_id:str,q:str=Query(default='',max_length=200),kind:Literal['Period','Event','Scene']|None=None,session:Session=Depends(get_database_session)):
    item=require_resource(deck_id,'deck',session)
    cards=list(session.scalars(select(ReferenceCardModel).where(ReferenceCardModel.resource_id==deck_id).order_by(ReferenceCardModel.ordinal)))
    needle=q.strip().casefold()
    filtered=[card for card in cards if (kind is None or card.kind==kind) and (not needle or needle in f'{card.title}\n{card.body}\n{card.author or ""}'.casefold())]
    return {**item.data,'referenceOnly':True,'totalCards':len(cards),'matchedCards':len(filtered),
        'cards':[{'id':card.id,'parentId':card.parent_id,'kind':card.kind,'title':card.title,'body':card.body,'author':card.author,
            'position':card.position,'ordinal':card.ordinal,**card.data} for card in filtered]}
